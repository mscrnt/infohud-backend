# This script contains the updates needed for app.py to use Redis

# Update /api/displays endpoint:
"""
@app.route('/api/displays', methods=['GET'])
def list_displays():
    displays = display_store.get_all_displays()
    return jsonify({'displays': displays})
"""

# Update /api/display/<display_id>/flash:
"""
@app.route('/api/display/<display_id>/flash', methods=['POST'])
def flash_message(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    message = data.get('message', '')
    duration = data.get('duration', 30)
    
    resolution = display.get('resolution', '400x600')
    image_path = image_generator.create_flash_message(message, resolution)
    
    display_store.set_display_state(display_id, {
        'current_content': 'flash',
        'flash_until': (datetime.now() + timedelta(seconds=duration)).isoformat(),
        'manual_override': 'true'
    })
    
    return jsonify({'status': 'flash message sent'})
"""

# Update /api/display/<display_id>/content:
"""
@app.route('/api/display/<display_id>/content', methods=['POST'])
def set_display_content(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    content_type = data.get('content_type')
    
    if content_type not in settings['enabled_types']:
        return jsonify({'error': 'Invalid content type'}), 400
    
    display_store.set_display_content(display_id, content_type)
    
    return jsonify({'status': 'content type updated'})
"""

# Update /api/display/<display_id>/settings to configure per-display settings:
"""
@app.route('/api/display/<display_id>/settings', methods=['GET'])
def get_display_settings(display_id):
    state = display_store.get_display_state(display_id)
    if not state:
        return jsonify({'error': 'Display not found'}), 404
    
    return jsonify({
        'rotation_enabled': state.get('rotation_enabled', 'true') == 'true',
        'rotation_interval': int(state.get('rotation_interval', DISPLAY_ROTATION_TIME)),
        'content_sequence': state.get('content_sequence', ['weather', 'stocks', 'news', 'images']),
        'current_content': state.get('current_content', 'weather')
    })

@app.route('/api/display/<display_id>/settings', methods=['POST'])
def update_display_settings(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    data = request.json
    updates = {}
    
    if 'rotation_enabled' in data:
        updates['rotation_enabled'] = 'true' if data['rotation_enabled'] else 'false'
    
    if 'rotation_interval' in data:
        updates['rotation_interval'] = str(data['rotation_interval'])
    
    if 'content_sequence' in data:
        updates['content_sequence'] = data['content_sequence']
        
    if updates:
        display_store.set_display_state(display_id, updates)
    
    return jsonify({'status': 'settings updated'})
"""

# Update reset and command endpoints:
"""
@app.route('/api/display/<display_id>/reset', methods=['POST'])
def reset_display(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    display_store.add_command(display_id, {
        'command': 'reset',
        'timestamp': datetime.now().isoformat()
    })
    
    return jsonify({'status': 'reset command sent'})

@app.route('/api/display/<display_id>/command', methods=['GET'])
def get_display_command(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    display_store.update_last_seen(display_id)
    commands = display_store.get_commands(display_id)
    
    return jsonify({'commands': commands})
"""

# Update logs endpoint:
"""
@app.route('/api/display/<display_id>/logs', methods=['POST'])
def receive_logs(display_id):
    display = display_store.get_display(display_id)
    if not display:
        return jsonify({'error': 'Display not registered'}), 404
    
    try:
        logs = request.json.get('logs', [])
        result = log_manager.store_logs(display_id, logs)
        
        if result:
            return jsonify({'status': 'logs received', 'count': len(logs)})
        else:
            return jsonify({'error': 'Failed to store logs'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500
"""

# Remove cleanup thread since Redis handles expiry:
"""
# No longer needed - Redis handles expiry automatically
# cleanup_thread = threading.Thread(target=cleanup_stale_displays, daemon=True)
# cleanup_thread.start()
"""