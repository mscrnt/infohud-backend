import os
import json
import hashlib
from datetime import datetime, timedelta
from flask import Flask, jsonify, send_file, request, render_template
from flask_cors import CORS
from dotenv import load_dotenv
import threading
import time
import io
import logging

from image_generator import ImageGenerator
from content_manager import ContentManager
from log_manager import LogManager
from image_storage import ImageStorage
from display_store import DisplayStore
from display_config import DEFAULT_DISPLAY_CONFIG, NEWS_SOURCES
from mqtt_manager import MQTTManager
from update_manager import UpdateManager
from ntp_server import setup_ntp_server

load_dotenv()

app = Flask(__name__,
            template_folder=os.path.join(os.path.dirname(__file__), '..', 'templates'),
            static_folder=os.path.join(os.path.dirname(__file__), '..', 'static'))
CORS(app)

# Set up logging
logger = logging.getLogger(__name__)

# Configuration
CACHE_DIR = os.path.join(os.path.dirname(__file__), '..', 'cache')
CONFIG_DIR = os.path.join(os.path.dirname(__file__), '..', 'config')
DISPLAY_ROTATION_TIME = int(os.getenv('DISPLAY_ROTATION_TIME', '300'))  # 5 minutes

# Ensure directories exist
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(CONFIG_DIR, exist_ok=True)

# Initialize managers
content_manager = ContentManager()
image_generator = ImageGenerator()
log_manager = LogManager()
image_storage = ImageStorage()
display_store = DisplayStore()
mqtt_manager = MQTTManager(display_store)
update_manager = UpdateManager()

# Settings
settings = {
    'rotation_time': DISPLAY_ROTATION_TIME,
    'enabled_types': ['weather', 'stocks', 'news', 'images']
}

# Global settings for API configurations
global_settings = {
    'weather': {
        'provider': 'python-weather',
        'api_key': os.getenv('WEATHER_API_KEY', '')
    },
    'stocks': {
        'provider': 'yfinance',
        'api_key': os.getenv('STOCKS_API_KEY', '')
    },
    'news': {
        'enabled_sources': ['nytimes', 'bbc', 'cnn', 'reuters', 'hackernews'],
        'api_key': os.getenv('NEWS_API_KEY', ''),
        'custom_feeds': {}
    },
    'images': {
        'unsplash_key': os.getenv('UNSPLASH_API_KEY', ''),
        'pexels_key': os.getenv('PEXELS_API_KEY', '')
    }
}

# Load global settings from file if exists
global_settings_path = os.path.join(CONFIG_DIR, 'global_settings.json')
if os.path.exists(global_settings_path):
    try:
        with open(global_settings_path, 'r') as f:
            loaded_settings = json.load(f)
            global_settings.update(loaded_settings)
    except Exception as e:
        print(f"Error loading global settings: {e}")

# Pass custom feeds to content manager if available
if global_settings.get('news', {}).get('custom_feeds'):
    content_manager.custom_news_feeds = global_settings['news']['custom_feeds']

@app.route('/')
def index():
    """Serve the web UI"""
    return render_template('index.html')

@app.route('/api/register', methods=['POST'])
def register_display():
    """Register a new display device"""
    data = request.json
    display_id = data.get('display_id')
    if not display_id:
        # Generate ID from MAC address or IP
        display_id = hashlib.md5(request.remote_addr.encode()).hexdigest()[:8]
    
    display_info = {
        'name': data.get('name', f'Display {display_id}'),
        'resolution': data.get('resolution', '400x600'),
        'display_type': data.get('display_type', 'waveshare_4in0e'),
        'ip': request.remote_addr
    }
    
    # Register in Redis
    if display_store.register_display(display_id, display_info):
        # Create folders in MinIO for this display
        try:
            # Create a placeholder file in each bucket to ensure folders exist
            # For logs bucket
            placeholder_log = {
                'display_id': display_id,
                'message': 'Display registered',
                'timestamp': datetime.now().isoformat()
            }
            log_manager.store_logs(display_id, [placeholder_log])
            
            # For images bucket - create a .keep file
            placeholder_name = f"{display_id}/.keep"
            image_storage.client.put_object(
                image_storage.bucket_name,
                placeholder_name,
                io.BytesIO(b''),
                length=0
            )
            logger.info(f"Created MinIO folders for display {display_id}")
        except Exception as e:
            logger.warning(f"Error creating MinIO folders for display {display_id}: {e}")
            
        return jsonify({'display_id': display_id, 'status': 'registered'})
    else:
        return jsonify({'error': 'Failed to register display'}), 500

@app.route('/api/display/<display_id>/current', methods=['GET'])
def get_current_image(display_id):
    """Get the current image for a display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    # Update last seen
    display_store.update_last_seen(display_id)
    
    # Get display state
    state = display_store.get_display_state(display_id)
    if not state:
        return jsonify({'error': 'Display state not found'}), 404
    
    # Check if we need to rotate content
    rotation_interval = int(state.get('rotation_interval', DISPLAY_ROTATION_TIME))
    last_rotation = datetime.fromisoformat(state.get('last_rotation', datetime.now().isoformat()))
    
    # Only rotate if not manually overridden and rotation is enabled
    if (state.get('manual_override', 'false') == 'false' and 
        state.get('rotation_enabled', 'true') == 'true' and
        datetime.now() - last_rotation > timedelta(seconds=rotation_interval)):
        
        # Get next content in sequence
        next_content = display_store.get_next_content(display_id)
        display_store.set_display_state(display_id, {
            'current_content': next_content,
            'last_rotation': datetime.now().isoformat()
        })
        content_type = next_content
    else:
        content_type = state.get('current_content', 'weather')
    
    # Get display configuration
    config = display_store.get_display_config(display_id) or DEFAULT_DISPLAY_CONFIG
    
    # Add display_id to config for image storage
    config['display_id'] = display_id
    
    # Add display type from registration info
    config['display_type'] = display.get('display_type', 'waveshare_4in0e')
    
    # Add header info from client if available
    if state and 'header_info' in state:
        config['header_info'] = state['header_info']
        print(f"DEBUG: Found header_info in state for display {display_id}: {state['header_info']}")
    else:
        print(f"DEBUG: No header_info in state for display {display_id}")
    
    # Check if client wants no header (hybrid mode)
    no_header = request.args.get('no_header', 'false').lower() == 'true'
    
    # Check if client is overriding orientation
    if 'orientation' in request.args:
        config['orientation'] = request.args.get('orientation')
    
    # Generate or get cached image with display-specific config
    resolution = display.get('resolution', '400x600')
    
    # If height is specified (for body-only images), adjust resolution
    if no_header and 'height' in request.args:
        custom_height = request.args.get('height')
        # For landscape mode, keep width the same, just reduce height
        if config.get('orientation') == 'landscape':
            resolution = f"600x{custom_height}"  # 600x338 for body only
        else:
            resolution = f"400x{custom_height}"  # 400xHeight for portrait
    
    image_path = image_generator.get_image(content_type, resolution, config, no_header)

    if image_path and os.path.exists(image_path):
        # Store the image path in display state for preview endpoint
        display_store.set_display_state(display_id, {
            'last_image_path': image_path
        })
        return send_file(image_path, mimetype='image/png')
    else:
        return jsonify({'error': 'Failed to generate image'}), 500

@app.route('/api/display/<display_id>/flash', methods=['POST'])
def flash_message(display_id):
    """Send a flash message to a specific display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    message = data.get('message', '')
    duration = data.get('duration', 30)
    
    # Generate flash message image
    resolution = display.get('resolution', '400x600')
    image_path = image_generator.create_flash_message(message, resolution)
    
    # Set display to show flash message
    display_store.set_display_state(display_id, {
        'current_content': 'flash',
        'flash_until': datetime.now().isoformat(),
        'flash_duration': duration
    })
    
    return jsonify({'status': 'flash message sent'})

@app.route('/api/displays', methods=['GET'])
def list_displays():
    """List all registered displays"""
    # get_all_displays() returns a list, not a dict
    displays = display_store.get_all_displays()
    return jsonify({'displays': displays})

@app.route('/api/content/refresh', methods=['POST'])
def refresh_content():
    """Force refresh of content cache"""
    content_type = request.json.get('type', 'all')
    content_manager.refresh_content(content_type)
    return jsonify({'status': 'content refreshed'})

@app.route('/api/display/<display_id>/content', methods=['POST'])
def set_display_content(display_id):
    """Set the content type for a specific display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    content_type = data.get('content_type')
    
    if content_type not in settings['enabled_types']:
        return jsonify({'error': 'Invalid content type'}), 400
    
    display_store.set_display_state(display_id, {
        'current_content': content_type,
        'last_rotation': datetime.now().isoformat()
    })
    
    return jsonify({'status': 'content type updated'})

@app.route('/api/display/<display_id>/preview', methods=['GET'])
def get_display_preview(display_id):
    """Get a preview image for the display card - returns the last image sent to the display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404

    # Get display state to find the last sent image
    state = display_store.get_display_state(display_id)

    # Check if we have a cached image path from the last request
    if state and 'last_image_path' in state:
        last_image_path = state['last_image_path']
        if os.path.exists(last_image_path):
            return send_file(last_image_path, mimetype='image/png')

    # Fallback: Find most recent cached image for this display's current content
    content_type = state.get('current_content', 'weather') if state else 'weather'
    cache_dir = os.path.join(os.path.dirname(__file__), '..', 'cache', 'images')

    # Look for most recent image matching content type
    import glob
    pattern = os.path.join(cache_dir, f"{content_type}_*.png")
    matching_images = glob.glob(pattern)

    if matching_images:
        # Sort by modification time, get most recent
        matching_images.sort(key=os.path.getmtime, reverse=True)
        return send_file(matching_images[0], mimetype='image/png')

    # If no cached image found, generate a new one
    config = display_store.get_display_config(display_id) or DEFAULT_DISPLAY_CONFIG
    config['display_id'] = display_id
    config['display_type'] = display.get('display_type', 'waveshare_4in0e')

    if state and 'header_info' in state:
        config['header_info'] = state['header_info']

    resolution = display.get('resolution', '400x600')
    image_path = image_generator.get_image(content_type, resolution, config, no_header=False)

    if image_path and os.path.exists(image_path):
        return send_file(image_path, mimetype='image/png')
    else:
        return jsonify({'error': 'Failed to generate preview'}), 500

@app.route('/api/settings', methods=['GET'])
def get_settings():
    """Get current settings"""
    return jsonify(settings)

@app.route('/api/settings', methods=['POST'])
def update_settings():
    """Update settings"""
    data = request.json
    
    if 'rotation_time' in data:
        settings['rotation_time'] = int(data['rotation_time'])
    
    if 'enabled_types' in data:
        settings['enabled_types'] = data['enabled_types']
    
    # Save settings to file
    settings_path = os.path.join(CONFIG_DIR, 'settings.json')
    with open(settings_path, 'w') as f:
        json.dump(settings, f, indent=2)
    
    return jsonify({'status': 'settings updated'})

@app.route('/api/display/<display_id>/logs', methods=['POST'])
def receive_logs(display_id):
    """Receive logs from a display client"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        logs = request.json.get('logs', [])
        
        # Forward logs to MinIO
        result = log_manager.store_logs(display_id, logs)
        
        if result:
            return jsonify({'status': 'logs received', 'count': len(logs)})
        else:
            return jsonify({'error': 'Failed to store logs'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/reset', methods=['POST'])
def reset_display(display_id):
    """Send reset command to a display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    # Mark display for reset
    state = display_store.get_display_state(display_id) or {}
    state['reset_requested'] = True
    state['reset_time'] = datetime.now().isoformat()
    display_store.set_display_state(display_id, state)
    
    return jsonify({'status': 'reset command sent'})

@app.route('/api/display/<display_id>/header', methods=['POST'])
def update_display_header(display_id):
    """Update display header information from client"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    header_info = {
        'time': data.get('time'),
        'date': data.get('date'),
        'weather': data.get('weather'),
        'last_update': datetime.now().isoformat()
    }
    
    # Store header info in display state
    display_store.set_display_state(display_id, {
        'header_info': header_info
    })
    
    return jsonify({'status': 'header info updated'})

@app.route('/api/display/<display_id>/command', methods=['GET'])
def get_display_command(display_id):
    """Get pending commands for a display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    # Update last seen
    display_store.update_last_seen(display_id)
    
    # Check for pending commands
    commands = []
    
    state = display_store.get_display_state(display_id)
    if state:
        
        # Check for reset request
        if state.get('reset_requested', False):
            commands.append({
                'command': 'reset',
                'timestamp': state.get('reset_time', datetime.now()).isoformat()
            })
            # Clear the reset flag
            state['reset_requested'] = False
    
    return jsonify({'commands': commands})

@app.route('/api/display/<display_id>/config', methods=['GET'])
def get_display_config(display_id):
    """Get display configuration"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    config = display_store.get_display_config(display_id)
    if not config:
        # Return defaults if no config exists
        config = DEFAULT_DISPLAY_CONFIG
    
    return jsonify(config)

@app.route('/api/display/<display_id>/config', methods=['POST'])
def update_display_config(display_id):
    """Update display configuration"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    updates = request.json
    
    # Update configuration
    if display_store.update_display_config(display_id, updates):
        # Clear manual override when config is updated
        display_store.set_display_state(display_id, {
            'manual_override': 'false'
        })
        return jsonify({'status': 'configuration updated'})
    else:
        return jsonify({'error': 'Failed to update configuration'}), 400

@app.route('/api/display/<display_id>/config/reset', methods=['POST'])
def reset_display_config(display_id):
    """Reset display configuration to defaults"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    if display_store.set_display_config(display_id, DEFAULT_DISPLAY_CONFIG):
        return jsonify({'status': 'configuration reset to defaults'})
    else:
        return jsonify({'error': 'Failed to reset configuration'}), 500

@app.route('/api/config/options', methods=['GET'])
def get_config_options():
    """Get available configuration options"""
    from display_config import NEWS_TOPICS, STOCK_CATEGORIES
    return jsonify({
        'orientations': ['portrait', 'landscape', 'auto'],
        'units': ['imperial', 'metric'],
        'fit_modes': ['contain', 'cover', 'fit'],
        'news_topics': NEWS_TOPICS,
        'stock_categories': STOCK_CATEGORIES,
        'content_types': ['weather', 'stocks', 'news', 'images'],
        'extra_content_types': ['air_quality', 'traffic', 'events'],
        'default_config': DEFAULT_DISPLAY_CONFIG
    })

@app.route('/api/global-settings', methods=['GET'])
def get_global_settings():
    """Get global API settings"""
    return jsonify(global_settings)

@app.route('/api/global-settings', methods=['POST'])
def update_global_settings():
    """Update global API settings"""
    global global_settings
    
    data = request.json
    
    # Update settings
    global_settings.update(data)
    
    # Save to file
    try:
        with open(global_settings_path, 'w') as f:
            json.dump(global_settings, f, indent=2)
        
        # Update content manager with new API keys if needed
        if 'news' in data and 'custom_feeds' in data['news']:
            # Pass custom feeds to content manager
            content_manager.custom_news_feeds = data['news']['custom_feeds']
        
        return jsonify({'status': 'global settings updated'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/upload', methods=['POST'])
def upload_image(display_id):
    """Upload an image for a specific display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    if 'image' not in request.files:
        return jsonify({'error': 'No image file provided'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    # Check file type
    allowed_extensions = {'.jpg', '.jpeg', '.png', '.gif'}
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in allowed_extensions:
        return jsonify({'error': 'Invalid file type. Allowed: JPG, PNG, GIF'}), 400
    
    try:
        # Read file data
        file_data = file.read()
        
        # Upload to MinIO
        image_info = image_storage.upload_display_image(
            display_id=display_id,
            file_data=file_data,
            filename=file.filename,
            content_type=file.content_type or 'image/jpeg'
        )
        
        if image_info:
            return jsonify({
                'status': 'uploaded',
                'image': image_info
            })
        else:
            return jsonify({'error': 'Failed to upload image'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/images', methods=['GET'])
def list_display_images(display_id):
    """List all images for a specific display"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        images = image_storage.list_display_images(display_id)
        return jsonify({'images': images})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/images/<path:object_name>', methods=['DELETE'])
def delete_display_image(display_id, object_name):
    """Delete a specific image"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    # Verify the image belongs to this display
    if not object_name.startswith(f"{display_id}/"):
        return jsonify({'error': 'Image does not belong to this display'}), 403
    
    try:
        if image_storage.delete_display_image(object_name):
            return jsonify({'status': 'deleted'})
        else:
            return jsonify({'error': 'Failed to delete image'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'displays_connected': display_store.get_display_count(),
        'uptime': time.time()
    })

def cleanup_stale_displays():
    """Remove displays that haven't checked in recently"""
    while True:
        time.sleep(60)  # Check every minute
        try:
            # Use display_store's built-in cleanup if available
            # For now, we'll rely on Redis TTL for automatic cleanup
            pass
        except Exception as e:
            print(f"Error in cleanup thread: {e}")

# MQTT Management Endpoints
@app.route('/api/mqtt-config', methods=['GET'])
def get_mqtt_config():
    """Get MQTT configuration for clients"""
    return jsonify({
        'host': os.getenv('MQTT_HOST', '192.168.69.11'),
        'port': int(os.getenv('MQTT_PORT', 1883)),
        'username': os.getenv('MQTT_USERNAME', 'teslamate'),
        'password': os.getenv('MQTT_PASSWORD', '123qwe')
    })

@app.route('/api/mqtt/status', methods=['GET'])
def get_mqtt_status():
    """Get MQTT connection status"""
    return jsonify(mqtt_manager.get_connection_status())

@app.route('/api/display/<display_id>/restart', methods=['POST'])
def restart_display(display_id):
    """Restart a display client via MQTT"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        command_id = mqtt_manager.restart_client(display_id)
        return jsonify({
            'status': 'command sent',
            'command_id': command_id
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/reboot', methods=['POST'])
def reboot_display(display_id):
    """Reboot a display device via MQTT"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        command_id = mqtt_manager.reboot_client(display_id)
        return jsonify({
            'status': 'command sent',
            'command_id': command_id
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/clear-cache', methods=['POST'])
def clear_display_cache(display_id):
    """Clear cache on a display via MQTT"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        command_id = mqtt_manager.clear_client_cache(display_id)
        return jsonify({
            'status': 'command sent',
            'command_id': command_id
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/display/<display_id>/push-config', methods=['POST'])
def push_display_config(display_id):
    """Push configuration to a display via MQTT"""
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        mqtt_manager.send_client_config(display_id)
        return jsonify({'status': 'configuration pushed'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/updates/push', methods=['POST'])
def push_update():
    """Push code update to all displays"""
    data = request.json
    version = data.get('version')
    url = data.get('url')
    checksum = data.get('checksum')
    
    if not all([version, url, checksum]):
        return jsonify({'error': 'Missing required fields'}), 400
    
    try:
        mqtt_manager.push_code_update(version, url, checksum)
        return jsonify({'status': 'update notification sent'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Update Management Endpoints
@app.route('/api/updates/create', methods=['POST'])
def create_update():
    """Create a new update package"""
    data = request.json
    version = data.get('version')
    source_dir = data.get('source_dir', '/mnt/d/Projects/infohud')
    changelog = data.get('changelog', '')
    
    if not version:
        return jsonify({'error': 'Version required'}), 400
    
    try:
        package_path, checksum = update_manager.create_update_package(
            source_dir, version, changelog
        )
        
        # Get the download URL
        latest = update_manager.get_latest_version()
        
        return jsonify({
            'status': 'update package created',
            'version': version,
            'checksum': checksum,
            'download_url': latest['download_url'],
            'size': latest['size']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/updates/latest', methods=['GET'])
def get_latest_update():
    """Get information about the latest update"""
    try:
        latest = update_manager.get_latest_version()
        return jsonify(latest)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/updates/list', methods=['GET'])
def list_updates():
    """List all available updates"""
    try:
        versions = update_manager.list_versions()
        return jsonify({'versions': versions})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/updates/download/<version>', methods=['GET'])
def download_update(version):
    """Download a specific update package"""
    try:
        package_path = update_manager.get_update_package_path(version)
        if not package_path:
            return jsonify({'error': 'Version not found'}), 404
        
        return send_file(package_path, as_attachment=True,
                        download_name=f'infohud-client-{version}.tar.gz')
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/updates/deploy', methods=['POST'])
def deploy_update():
    """Deploy update to all clients"""
    data = request.json
    version = data.get('version', 'latest')
    
    try:
        # Get version info
        if version == 'latest':
            update_info = update_manager.get_latest_version()
            if not update_info['available']:
                return jsonify({'error': 'No updates available'}), 404
            version = update_info['version']
        else:
            update_info = update_manager.get_version_info(version)
            if not update_info:
                return jsonify({'error': 'Version not found'}), 404
        
        # Construct download URL
        base_url = request.host_url.rstrip('/')
        download_url = f"{base_url}/api/updates/download/{version}"
        
        # Push update notification via MQTT
        mqtt_manager.push_code_update(
            version,
            download_url,
            update_info['checksum']
        )
        
        return jsonify({
            'status': 'update deployed',
            'version': version,
            'notified_clients': 'all'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Start cleanup thread
cleanup_thread = threading.Thread(target=cleanup_stale_displays, daemon=True)
cleanup_thread.start()

# Setup NTP server (using high port to avoid permission issues)
ntp_port = int(os.getenv('NTP_PORT', '1123'))
ntp_server = setup_ntp_server(app, port=ntp_port)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5110, debug=True)