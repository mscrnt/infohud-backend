"""
Display Configuration Schema and Defaults
"""

# Default display configuration
DEFAULT_DISPLAY_CONFIG = {
    # Display settings
    'orientation': 'portrait',  # 'portrait', 'landscape', 'auto'
    'resolution': '400x600',
    'rotation_enabled': True,
    'rotation_interval': 300,  # seconds
    
    # Location settings (affects weather, news, stocks regional indices)
    'location': 'Seattle, WA',  # Display physical location
    'timezone': 'America/Los_Angeles',  # Display timezone
    
    # Content configuration
    'content': {
        'weather': {
            'enabled': True,
            'location': None,  # None = use display location, or override with specific location
            'units': 'imperial',  # 'imperial' or 'metric'
            'extended_forecast': True,
            'show_alerts': True,
            'update_interval': 3600,  # 1 hour
        },
        'stocks': {
            'enabled': True,
            'symbols': ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'NVDA'],  # Specific symbols
            'categories': ['tech'],  # Categories: tech, finance, healthcare, energy, consumer, crypto
            'show_indices': True,  # Show market indices (S&P 500, etc.)
            'include_regional': True,  # Include regional indices based on location
            'update_interval': 300,  # 5 minutes
        },
        'news': {
            'enabled': True,
            'topics': ['general', 'tech', 'business'],  # Topics to include
            'prefer_local': True,  # Prioritize local news sources
            'max_articles': 20,
            'update_interval': 1800,  # 30 minutes
        },
        'images': {
            'enabled': True,
            'sources': ['display'],  # 'display' = MinIO per-display images
            'slideshow_interval': 60,  # seconds per image
            'fit_mode': 'contain',  # 'contain', 'cover', 'fit'
        },
        'extras': {
            'air_quality': False,
            'traffic': False,
            'events': False,
            'public_transit': False
        }
    },
    
    # Display sequence (order matters)
    'content_sequence': ['weather', 'stocks', 'news', 'images'],
    
    # Display schedule (optional, for future)
    'schedule': {
        'enabled': False,
        'quiet_hours': {
            'enabled': False,
            'start': '22:00',
            'end': '07:00'
        },
        'content_schedule': []  # Future: different content at different times
    }
}

# Validation rules
ORIENTATION_OPTIONS = ['portrait', 'landscape', 'auto']
UNITS_OPTIONS = ['imperial', 'metric']
FIT_MODE_OPTIONS = ['contain', 'cover', 'fit']

# News topics available
NEWS_TOPICS = ['general', 'tech', 'politics', 'business', 'science', 'entertainment', 'sports', 'health']

# Stock categories available
STOCK_CATEGORIES = ['tech', 'finance', 'healthcare', 'energy', 'consumer', 'crypto']

# News source configurations
NEWS_SOURCES = {
    'nytimes': {
        'name': 'New York Times',
        'rss_url': 'https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml',
        'categories': {
            'technology': 'https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml',
            'business': 'https://rss.nytimes.com/services/xml/rss/nyt/Business.xml',
            'science': 'https://rss.nytimes.com/services/xml/rss/nyt/Science.xml',
            'world': 'https://rss.nytimes.com/services/xml/rss/nyt/World.xml'
        }
    },
    'bbc': {
        'name': 'BBC News',
        'rss_url': 'http://feeds.bbci.co.uk/news/rss.xml',
        'categories': {
            'technology': 'http://feeds.bbci.co.uk/news/technology/rss.xml',
            'business': 'http://feeds.bbci.co.uk/news/business/rss.xml',
            'science': 'http://feeds.bbci.co.uk/news/science_and_environment/rss.xml',
            'world': 'http://feeds.bbci.co.uk/news/world/rss.xml'
        }
    },
    'reuters': {
        'name': 'Reuters',
        'rss_url': 'https://www.reutersagency.com/feed/',
        'categories': {
            'technology': 'https://www.reutersagency.com/feed/?taxonomy=best-topics&post_type=best',
            'business': 'https://www.reutersagency.com/feed/?taxonomy=best-sectors&post_type=best',
        }
    }
}

def merge_configs(base_config: dict, updates: dict) -> dict:
    """Deep merge configuration updates into base config"""
    import copy
    result = copy.deepcopy(base_config)
    
    def deep_update(d, u):
        for k, v in u.items():
            if isinstance(v, dict):
                d[k] = deep_update(d.get(k, {}), v)
            else:
                d[k] = v
        return d
    
    return deep_update(result, updates)

def validate_config(config: dict) -> tuple[bool, list[str]]:
    """Validate display configuration"""
    errors = []
    
    # Validate orientation
    if config.get('orientation') not in ORIENTATION_OPTIONS:
        errors.append(f"Invalid orientation: {config.get('orientation')}")
    
    # Validate weather units
    if config.get('content', {}).get('weather', {}).get('units') not in UNITS_OPTIONS:
        errors.append(f"Invalid weather units: {config.get('content', {}).get('weather', {}).get('units')}")
    
    # Validate image fit mode
    if config.get('content', {}).get('images', {}).get('fit_mode') not in FIT_MODE_OPTIONS:
        errors.append(f"Invalid image fit mode: {config.get('content', {}).get('images', {}).get('fit_mode')}")
    
    # Validate content sequence
    sequence = config.get('content_sequence', [])
    valid_content = ['weather', 'stocks', 'news', 'images']
    for item in sequence:
        if item not in valid_content:
            errors.append(f"Invalid content type in sequence: {item}")
    
    # Validate stock symbols (basic check)
    stocks = config.get('content', {}).get('stocks', {}).get('symbols', [])
    if not isinstance(stocks, list):
        errors.append("Stock symbols must be a list")
    elif len(stocks) > 20:
        errors.append("Maximum 20 stock symbols allowed")
    
    return len(errors) == 0, errors