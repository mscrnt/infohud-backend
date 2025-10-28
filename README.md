# InfoHUD Backend Server

A centralized backend server for managing multiple InfoHUD ePaper displays. This server handles all content generation, caching, and device management, allowing Pi Zero devices to simply fetch and display images.

## Features

- **Web Dashboard**: Manage all connected displays from a single interface
- **Multi-Display Support**: Handle multiple ePaper displays from one server
- **Content Generation**: Weather, stocks, news, and custom images
- **Flash Messages**: Send urgent messages to any or all displays
- **Automatic Rotation**: Configurable content rotation intervals
- **REST API**: Simple API for display clients
- **Caching**: Intelligent caching to reduce API calls

## Architecture

```
┌─────────────────┐         ┌─────────────────┐
│   Pi Zero #1    │         │   Pi Zero #2    │
│  (Display Only) │         │  (Display Only) │
└────────┬────────┘         └────────┬────────┘
         │                            │
         │ HTTP Request               │ HTTP Request
         │ (Get Image)                │ (Get Image)
         │                            │
         ▼                            ▼
┌─────────────────────────────────────────────┐
│           InfoHUD Backend Server            │
│                                             │
│  ┌─────────────┐  ┌──────────────────────┐ │
│  │  Web UI     │  │  Content Generation  │ │
│  │ Dashboard   │  │  - Weather API       │ │
│  └─────────────┘  │  - Stock Data        │ │
│                   │  - News Feeds        │ │
│  ┌─────────────┐  │  - Image Processing  │ │
│  │   REST API  │  └──────────────────────┘ │
│  │  Endpoints  │                           │
│  └─────────────┘  ┌──────────────────────┐ │
│                   │  Device Management   │ │
│                   │  - Registration      │ │
│                   │  - Status Tracking   │ │
│                   └──────────────────────┘ │
└─────────────────────────────────────────────┘
```

## Quick Start

### 1. Install Backend Server

```bash
# Clone the repository
cd /opt
git clone <your-repo-url> infohud-backend
cd infohud-backend

# Install dependencies
pip3 install -r requirements.txt

# Create .env file
cp .env.example .env
# Edit .env with your API keys and settings

# Run the server
python3 src/app.py
```

### 2. Access Web Dashboard

Open your browser and navigate to `http://<server-ip>:5110`

### 3. Configure Pi Zero Clients

On each Pi Zero device:

```bash
# Update the client configuration
cd /opt/infohud
cp src/.env.client src/.env
# Edit .env and set BACKEND_URL to your server IP

# Install the systemd service
sudo cp systemd/infohud-client.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable infohud-client
sudo systemctl start infohud-client
```

## API Endpoints

- `GET /` - Web dashboard
- `POST /api/register` - Register a new display
- `GET /api/display/{id}/current` - Get current image for display
- `POST /api/display/{id}/flash` - Send flash message
- `GET /api/displays` - List all displays
- `POST /api/content/refresh` - Force content refresh
- `GET /api/health` - Health check

## Configuration

### Environment Variables (.env)

```bash
# API Keys
WEATHER_API_KEY=your_api_key
NEWS_API_KEY=your_api_key

# Display Settings
DISPLAY_ROTATION_TIME=300  # seconds
DEFAULT_LOCATION="Seattle, WA"

# Stock Symbols
STOCK_SYMBOLS=AAPL,GOOGL,MSFT,AMZN,NVDA
```

### Web UI Features

1. **Display Overview**: See all connected displays with status
2. **Individual Control**: Click any display to:
   - Change content type
   - Send flash messages
   - View current display
3. **Broadcast Messages**: Send alerts to all displays
4. **Content Settings**: Configure rotation timing and enabled content

## Running as a Service

```bash
# Create systemd service file
sudo nano /etc/systemd/system/infohud-backend.service
```

```ini
[Unit]
Description=InfoHUD Backend Server
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/opt/infohud-backend
Environment="PYTHONUNBUFFERED=1"
ExecStart=/usr/bin/python3 /opt/infohud-backend/src/app.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable infohud-backend
sudo systemctl start infohud-backend
```

## Development

### Adding New Content Types

1. Add fetcher method to `content_manager.py`
2. Add generator method to `image_generator.py`
3. Update content rotation list
4. Add UI controls in web dashboard

### Custom Images

Place images in `assets/images/` directory. Supported formats:
- JPEG
- PNG
- GIF (displayed as static)

## Troubleshooting

- **Display not connecting**: Check firewall rules, ensure port 5110 is open
- **No content showing**: Verify API keys in .env file
- **Display offline**: Check Pi Zero logs at `/var/log/infohud_client.log`

## License

Copyright (c) 2024 - See LICENSE file