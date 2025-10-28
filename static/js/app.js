let displays = {};
let currentDisplayId = null;
let settingsDisplayId = null; // Separate ID for settings modal
let updateInterval = null;
let globalSettings = {};

// Initialize on page load
document.addEventListener('DOMContentLoaded', function() {
    loadDisplays();
    loadGlobalSettings();
    // Update every 5 seconds
    updateInterval = setInterval(loadDisplays, 5000);
});

// Load and display all connected displays
async function loadDisplays() {
    try {
        const response = await fetch('/api/displays');
        const data = await response.json();
        
        displays = {};
        data.displays.forEach(display => {
            displays[display.id] = display;
        });
        
        updateDisplayGrid();
        updateStats();
    } catch (error) {
        console.error('Error loading displays:', error);
    }
}

// Update the display grid
function updateDisplayGrid() {
    const grid = document.getElementById('displays-grid');
    grid.innerHTML = '';
    
    if (Object.keys(displays).length === 0) {
        grid.innerHTML = '<p style="grid-column: 1/-1; text-align: center; color: #86868b;">No displays connected</p>';
        return;
    }
    
    Object.values(displays).forEach(display => {
        const card = createDisplayCard(display);
        grid.appendChild(card);
    });
}

// Create a display card element
function createDisplayCard(display) {
    const card = document.createElement('div');
    card.className = 'display-card';
    
    const lastSeen = new Date(display.last_seen);
    const isOnline = (new Date() - lastSeen) < 60000; // Online if seen in last minute
    
    if (!isOnline) {
        card.classList.add('offline');
    }
    
    card.innerHTML = `
        <div class="display-header">
            <span class="display-name">${display.name}</span>
            <span class="display-status ${isOnline ? '' : 'offline'}"></span>
        </div>
        <div class="display-preview">
            <img src="/api/display/${display.id}/preview" alt="${display.name}" onerror="this.style.display='none'">
        </div>
        <div class="display-info">
            <p>Resolution: ${display.resolution}</p>
            <p>Content: ${display.current_content}</p>
            <p>Last seen: ${formatTime(lastSeen)}</p>
        </div>
    `;
    
    card.onclick = () => openDisplayModal(display.id);
    
    return card;
}

// Open display detail modal
async function openDisplayModal(displayId) {
    const display = displays[displayId];
    if (!display) return;
    
    currentDisplayId = displayId;
    
    document.getElementById('modal-display-name').textContent = display.name;
    document.getElementById('modal-display-id').textContent = display.id;
    document.getElementById('modal-display-resolution').textContent = display.resolution;
    document.getElementById('modal-display-lastseen').textContent = formatTime(new Date(display.last_seen));
    document.getElementById('modal-display-content').textContent = display.current_content;
    
    // Update preview image
    const previewImg = document.getElementById('display-preview-img');
    previewImg.src = `/api/display/${displayId}/preview?t=${Date.now()}`;
    
    // Adjust preview image size based on resolution
    const [width, height] = display.resolution.split('x').map(Number);
    if (width > height) {
        // Landscape mode
        previewImg.style.maxWidth = '100%';
        previewImg.style.height = 'auto';
    } else {
        // Portrait mode
        previewImg.style.maxWidth = 'auto';
        previewImg.style.maxHeight = '70vh';
    }
    
    // Load display config to show current orientation
    try {
        const response = await fetch(`/api/display/${displayId}/config`);
        if (response.ok) {
            const config = await response.json();
            updateOrientationButtons(config.orientation || 'auto');
        }
    } catch (error) {
        console.error('Error loading display config:', error);
    }
    
    document.getElementById('display-modal').style.display = 'block';
}

// Close modal
function closeModal() {
    document.getElementById('display-modal').style.display = 'none';
    currentDisplayId = null;
}

// Send flash message to all displays
async function sendFlashMessage(target) {
    const message = document.getElementById('flash-message').value;
    const duration = document.getElementById('flash-duration').value;
    
    if (!message) {
        alert('Please enter a message');
        return;
    }
    
    try {
        if (target === 'all') {
            // Send to all displays
            const promises = Object.keys(displays).map(displayId => 
                fetch(`/api/display/${displayId}/flash`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({message, duration: parseInt(duration)})
                })
            );
            
            await Promise.all(promises);
            document.getElementById('flash-message').value = '';
            alert('Flash message sent to all displays');
        }
    } catch (error) {
        console.error('Error sending flash message:', error);
        alert('Error sending flash message');
    }
}

// Send flash message to specific display
async function sendFlashToDisplay() {
    if (!currentDisplayId) return;
    
    const message = document.getElementById('modal-flash-message').value;
    
    if (!message) {
        alert('Please enter a message');
        return;
    }
    
    try {
        const response = await fetch(`/api/display/${currentDisplayId}/flash`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({message, duration: 30})
        });
        
        if (response.ok) {
            document.getElementById('modal-flash-message').value = '';
            alert('Flash message sent');
            closeModal();
        }
    } catch (error) {
        console.error('Error sending flash message:', error);
        alert('Error sending flash message');
    }
}

// Set display content type
async function setDisplayContent(contentType) {
    if (!currentDisplayId) return;
    
    try {
        const response = await fetch(`/api/display/${currentDisplayId}/content`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({content_type: contentType})
        });
        
        if (response.ok) {
            displays[currentDisplayId].current_content = contentType;
            updateDisplayGrid();
            document.getElementById('modal-display-content').textContent = contentType;
            // Update preview
            document.getElementById('display-preview-img').src = 
                `/api/display/${currentDisplayId}/current?t=${Date.now()}`;
        }
    } catch (error) {
        console.error('Error setting display content:', error);
    }
}

// Refresh content
async function refreshContent(contentType) {
    try {
        const response = await fetch('/api/content/refresh', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({type: contentType})
        });
        
        if (response.ok) {
            alert('Content refresh initiated');
        }
    } catch (error) {
        console.error('Error refreshing content:', error);
    }
}

// Update settings
async function updateSettings() {
    const rotationTime = document.getElementById('rotation-time').value;
    const enabledTypes = Array.from(document.querySelectorAll('input[name="content-type"]:checked'))
        .map(cb => cb.value);
    
    try {
        const response = await fetch('/api/settings', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                rotation_time: parseInt(rotationTime),
                enabled_types: enabledTypes
            })
        });
        
        if (response.ok) {
            alert('Settings updated');
        }
    } catch (error) {
        console.error('Error updating settings:', error);
    }
}

// Update stats
function updateStats() {
    const displayCount = Object.keys(displays).length;
    document.getElementById('display-count').textContent = 
        `${displayCount} Display${displayCount !== 1 ? 's' : ''} Connected`;
    
    document.getElementById('last-update').textContent = 
        `Last Update: ${formatTime(new Date())}`;
}

// Format time
function formatTime(date) {
    const now = new Date();
    const diff = now - date;
    
    if (diff < 60000) {
        return 'Just now';
    } else if (diff < 3600000) {
        const minutes = Math.floor(diff / 60000);
        return `${minutes} minute${minutes !== 1 ? 's' : ''} ago`;
    } else if (diff < 86400000) {
        const hours = Math.floor(diff / 3600000);
        return `${hours} hour${hours !== 1 ? 's' : ''} ago`;
    } else {
        return date.toLocaleString();
    }
}

// Reset display
async function resetDisplay() {
    if (!currentDisplayId) return;
    
    if (!confirm('Are you sure you want to reset this display?')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/display/${currentDisplayId}/reset`, {
            method: 'POST'
        });
        
        if (response.ok) {
            alert('Reset command sent to display');
            closeModal();
        } else {
            alert('Failed to send reset command');
        }
    } catch (error) {
        console.error('Error resetting display:', error);
        alert('Error resetting display');
    }
}

// Toggle display controls panel
function toggleDisplayControls() {
    const panel = document.getElementById('display-controls-panel');
    const button = document.querySelector('.toggle-controls');
    
    if (panel.style.display === 'none') {
        panel.style.display = 'block';
        button.innerHTML = '▼ Hide Controls';
    } else {
        panel.style.display = 'none';
        button.innerHTML = '▲ Show Controls';
    }
}

// Open global settings modal
async function openGlobalSettings() {
    // Load current global settings
    try {
        const response = await fetch('/api/global-settings');
        if (response.ok) {
            const settings = await response.json();
            globalSettings = settings;
            
            // Populate form with current settings
            document.getElementById('global-weather-api').value = settings.weather?.provider || 'python-weather';
            document.getElementById('global-weather-key').value = settings.weather?.api_key || '';
            document.getElementById('global-stocks-api').value = settings.stocks?.provider || 'yfinance';
            document.getElementById('global-stocks-key').value = settings.stocks?.api_key || '';
            document.getElementById('global-newsapi-key').value = settings.news?.api_key || '';
            document.getElementById('global-unsplash-key').value = settings.images?.unsplash_key || '';
            document.getElementById('global-pexels-key').value = settings.images?.pexels_key || '';
            
            // Populate custom feeds
            updateCustomFeedsList(settings.news?.custom_feeds || {});
        }
    } catch (error) {
        console.error('Error loading global settings:', error);
    }
    
    document.getElementById('global-settings-modal').style.display = 'block';
}

// Save global settings
async function saveGlobalSettings() {
    const settings = {
        weather: {
            provider: document.getElementById('global-weather-api').value,
            api_key: document.getElementById('global-weather-key').value
        },
        stocks: {
            provider: document.getElementById('global-stocks-api').value,
            api_key: document.getElementById('global-stocks-key').value
        },
        news: {
            enabled_sources: Array.from(document.querySelectorAll('input[name="global-news-source"]:checked')).map(cb => cb.value),
            api_key: document.getElementById('global-newsapi-key').value,
            custom_feeds: globalSettings.news?.custom_feeds || {}
        },
        images: {
            unsplash_key: document.getElementById('global-unsplash-key').value,
            pexels_key: document.getElementById('global-pexels-key').value
        }
    };
    
    try {
        const response = await fetch('/api/global-settings', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(settings)
        });
        
        if (response.ok) {
            alert('Global settings saved');
            closeGlobalSettingsModal();
            loadGlobalSettings();
        } else {
            alert('Failed to save global settings');
        }
    } catch (error) {
        console.error('Error saving global settings:', error);
        alert('Error saving global settings');
    }
}

// Load global settings
async function loadGlobalSettings() {
    try {
        const response = await fetch('/api/global-settings');
        if (response.ok) {
            globalSettings = await response.json();
        }
    } catch (error) {
        console.error('Error loading global settings:', error);
    }
}

// Add custom RSS feed
function addCustomFeed() {
    const name = document.getElementById('custom-feed-name').value.trim();
    const url = document.getElementById('custom-feed-url').value.trim();
    
    if (!name || !url) {
        alert('Please enter both feed name and URL');
        return;
    }
    
    if (!globalSettings.news) {
        globalSettings.news = {};
    }
    if (!globalSettings.news.custom_feeds) {
        globalSettings.news.custom_feeds = {};
    }
    
    globalSettings.news.custom_feeds[name] = url;
    
    // Clear inputs
    document.getElementById('custom-feed-name').value = '';
    document.getElementById('custom-feed-url').value = '';
    
    // Update list
    updateCustomFeedsList(globalSettings.news.custom_feeds);
}

// Update custom feeds list
function updateCustomFeedsList(feeds) {
    const list = document.getElementById('custom-feeds-list');
    list.innerHTML = '';
    
    Object.entries(feeds).forEach(([name, url]) => {
        const item = document.createElement('div');
        item.className = 'custom-feed-item';
        item.innerHTML = `
            <span><strong>${name}:</strong> ${url}</span>
            <button onclick="removeCustomFeed('${name}')" style="background-color: #ff3b30; padding: 4px 8px;">Remove</button>
        `;
        list.appendChild(item);
    });
}

// Remove custom feed
function removeCustomFeed(name) {
    if (globalSettings.news?.custom_feeds) {
        delete globalSettings.news.custom_feeds[name];
        updateCustomFeedsList(globalSettings.news.custom_feeds);
    }
}

// Close global settings modal
function closeGlobalSettingsModal() {
    document.getElementById('global-settings-modal').style.display = 'none';
}

// Open display settings modal
async function openDisplaySettings() {
    if (!currentDisplayId) return;
    
    // Store the display ID for settings modal
    settingsDisplayId = currentDisplayId;
    
    const display = displays[settingsDisplayId];
    document.getElementById('settings-display-name').textContent = display.name;
    
    // Load current configuration
    try {
        const response = await fetch(`/api/display/${settingsDisplayId}/config`);
        const config = await response.json();
        
        // Populate form with current config
        document.getElementById('orientation').value = config.orientation || 'auto';
        document.getElementById('weather-location').value = config.content?.weather?.location || 'Seattle, WA';
        document.getElementById('weather-units').value = config.content?.weather?.units || 'imperial';
        document.getElementById('stock-symbols').value = (config.content?.stocks?.symbols || ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA']).join(', ');
        
        // Populate news sources from global settings
        const newsSourcesDiv = document.getElementById('display-news-sources');
        newsSourcesDiv.innerHTML = '';
        
        // Add default sources
        const defaultSources = globalSettings.news?.enabled_sources || ['nytimes', 'bbc', 'cnn', 'reuters', 'hackernews'];
        defaultSources.forEach(source => {
            const label = document.createElement('label');
            label.innerHTML = `<input type="checkbox" name="news-source" value="${source}" ${(config.content?.news?.sources || ['nytimes']).includes(source) ? 'checked' : ''}> ${source.charAt(0).toUpperCase() + source.slice(1)}`;
            newsSourcesDiv.appendChild(label);
        });
        
        // Add custom feeds
        if (globalSettings.news?.custom_feeds) {
            Object.keys(globalSettings.news.custom_feeds).forEach(feedName => {
                const label = document.createElement('label');
                label.innerHTML = `<input type="checkbox" name="news-source" value="${feedName}" ${(config.content?.news?.sources || []).includes(feedName) ? 'checked' : ''}> ${feedName}`;
                newsSourcesDiv.appendChild(label);
            });
        }
        
        // Populate image sources based on global settings
        const imageSourcesDiv = document.getElementById('display-image-sources');
        imageSourcesDiv.innerHTML = '';
        
        const imageSources = [
            {value: 'local', label: 'Local Images', enabled: true},
            {value: 'unsplash', label: 'Unsplash', enabled: !!globalSettings.images?.unsplash_key},
            {value: 'pexels', label: 'Pexels', enabled: !!globalSettings.images?.pexels_key}
        ];
        
        imageSources.forEach(source => {
            const label = document.createElement('label');
            label.innerHTML = `<input type="checkbox" name="image-source" value="${source.value}" ${source.enabled ? '' : 'disabled'} ${(config.content?.images?.sources || ['local']).includes(source.value) ? 'checked' : ''}> ${source.label} ${!source.enabled ? '(Configure API key in global settings)' : ''}`;
            imageSourcesDiv.appendChild(label);
        });
        
        // Rotation settings
        document.getElementById('rotation-enabled').checked = config.rotation_enabled !== false;
        document.getElementById('rotation-interval').value = config.rotation_interval || 300;
        
        // Content sequence
        updateSequenceList(config.content_sequence || ['weather', 'stocks', 'news', 'images']);
        
        // Show modal
        document.getElementById('settings-modal').style.display = 'block';
        closeModal(); // Close the display detail modal
    } catch (error) {
        console.error('Error loading display config:', error);
        alert('Error loading display settings');
    }
}

// Update content sequence list
function updateSequenceList(sequence) {
    const list = document.getElementById('sequence-list');
    list.innerHTML = '';
    
    const allTypes = ['weather', 'stocks', 'news', 'images'];
    
    allTypes.forEach(type => {
        const item = document.createElement('div');
        item.className = 'sequence-item';
        item.innerHTML = `
            <label>
                <input type="checkbox" name="content-sequence" value="${type}" ${sequence.includes(type) ? 'checked' : ''}>
                ${type.charAt(0).toUpperCase() + type.slice(1)}
            </label>
        `;
        list.appendChild(item);
    });
}

// Update rotation settings state
function updateRotationSettings() {
    const enabled = document.getElementById('rotation-enabled').checked;
    document.getElementById('rotation-interval').disabled = !enabled;
}

// Save display settings
async function saveDisplaySettings() {
    if (!settingsDisplayId) {
        alert('No display selected');
        return;
    }
    
    // Gather form data
    const config = {
        orientation: document.getElementById('orientation').value,
        content: {
            weather: {
                location: document.getElementById('weather-location').value,
                units: document.getElementById('weather-units').value
            },
            stocks: {
                symbols: document.getElementById('stock-symbols').value.split(',').map(s => s.trim()).filter(s => s)
            },
            news: {
                sources: Array.from(document.querySelectorAll('input[name="news-source"]:checked')).map(cb => cb.value)
            },
            images: {
                sources: Array.from(document.querySelectorAll('input[name="image-source"]:checked')).map(cb => cb.value)
            }
        },
        rotation_enabled: document.getElementById('rotation-enabled').checked,
        rotation_interval: parseInt(document.getElementById('rotation-interval').value),
        content_sequence: Array.from(document.querySelectorAll('input[name="content-sequence"]:checked')).map(cb => cb.value)
    };
    
    try {
        const response = await fetch(`/api/display/${settingsDisplayId}/config`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(config)
        });
        
        if (response.ok) {
            alert('Display settings saved successfully');
            closeSettingsModal();
            loadDisplays(); // Refresh display list
        } else {
            alert('Failed to save display settings');
        }
    } catch (error) {
        console.error('Error saving display settings:', error);
        alert('Error saving display settings');
    }
}

// Reset display configuration to defaults
async function resetDisplayConfig() {
    if (!settingsDisplayId) {
        alert('No display selected');
        return;
    }
    
    if (!confirm('Are you sure you want to reset this display to default settings?')) {
        return;
    }
    
    try {
        const response = await fetch(`/api/display/${settingsDisplayId}/config/reset`, {
            method: 'POST'
        });
        
        if (response.ok) {
            alert('Display configuration reset to defaults');
            openDisplaySettings(); // Reload the form with defaults
        } else {
            alert('Failed to reset configuration');
        }
    } catch (error) {
        console.error('Error resetting configuration:', error);
        alert('Error resetting configuration');
    }
}

// Close settings modal
function closeSettingsModal() {
    document.getElementById('settings-modal').style.display = 'none';
    settingsDisplayId = null; // Clear settings display ID
}

// Refresh display preview
function refreshDisplayPreview() {
    if (!currentDisplayId) return;
    
    const previewImg = document.getElementById('display-preview-img');
    previewImg.src = `/api/display/${currentDisplayId}/current?t=${Date.now()}`;
    
    // Also update the display info
    loadDisplays();
}

// Update orientation button states
function updateOrientationButtons(currentOrientation) {
    // Remove active class from all buttons
    document.querySelectorAll('[id^="orient-"]').forEach(btn => {
        btn.classList.remove('active');
    });
    
    // Add active class to current orientation
    const activeBtn = document.getElementById(`orient-${currentOrientation}`);
    if (activeBtn) {
        activeBtn.classList.add('active');
    }
}

// Set display orientation
async function setDisplayOrientation(orientation) {
    if (!currentDisplayId) return;
    
    try {
        // Get current config
        const configResponse = await fetch(`/api/display/${currentDisplayId}/config`);
        const currentConfig = await configResponse.json();
        
        // Update only the orientation
        currentConfig.orientation = orientation;
        
        // Save updated config
        const response = await fetch(`/api/display/${currentDisplayId}/config`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(currentConfig)
        });
        
        if (response.ok) {
            updateOrientationButtons(orientation);
            // Refresh the image to show new orientation
            const previewImg = document.getElementById('display-preview-img');
            previewImg.src = `/api/display/${currentDisplayId}/current?t=${Date.now()}`;
        } else {
            alert('Failed to update orientation');
        }
    } catch (error) {
        console.error('Error updating orientation:', error);
        alert('Error updating orientation');
    }
}

// Close modal when clicking outside
window.onclick = function(event) {
    const displayModal = document.getElementById('display-modal');
    const settingsModal = document.getElementById('settings-modal');
    
    if (event.target === displayModal) {
        closeModal();
    } else if (event.target === settingsModal) {
        closeSettingsModal();
    } else if (event.target === document.getElementById('global-settings-modal')) {
        closeGlobalSettingsModal();
    }
}