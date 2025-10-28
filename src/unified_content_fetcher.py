"""
Unified Content Fetcher for InfoHUD
Handles weather, stocks, news and other content types with location awareness
"""

import os
import json
import time
import logging
import asyncio
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any, Tuple
import requests
import yfinance as yf
import python_weather
from geopy.geocoders import Nominatim
from news_fetcher import LocationNewsFecher

logger = logging.getLogger(__name__)

class UnifiedContentFetcher:
    def __init__(self):
        self.cache = {}
        self.location_cache = {}
        self.geolocator = Nominatim(user_agent="infohud-content-fetcher")
        self.news_fetcher = LocationNewsFecher()
        
        # Cache TTL for different content types
        self.cache_ttl = {
            'weather': 3600,      # 1 hour
            'stocks': 300,        # 5 minutes
            'news': 1800,         # 30 minutes
            'events': 3600,       # 1 hour
            'traffic': 600,       # 10 minutes
            'air_quality': 1800,  # 30 minutes
            'crypto': 300,        # 5 minutes
        }
        
        # API keys (loaded from environment)
        self.api_keys = {
            'apilayer': os.getenv('APILAYER_API_KEY', '8zjH6WdXdXn0kLPoeetbSH8F0LxxFHW0'),
            'openweather': os.getenv('OPENWEATHER_API_KEY', ''),
            'newsapi': os.getenv('NEWSAPI_KEY', ''),
        }
        
        # Stock market indices by region
        self.market_indices = {
            'us': ['^GSPC', '^DJI', '^IXIC', '^RUT'],  # S&P 500, Dow, Nasdaq, Russell 2000
            'uk': ['^FTSE'],  # FTSE 100
            'eu': ['^STOXX50E', '^GDAXI', '^FCHI'],  # Euro Stoxx 50, DAX, CAC 40
            'asia': ['^N225', '^HSI', '000001.SS'],  # Nikkei, Hang Seng, Shanghai
            'global': ['GC=F', 'CL=F', 'BTC-USD', 'ETH-USD'],  # Gold, Oil, Bitcoin, Ethereum
        }
        
        # Popular stocks by category
        self.stock_categories = {
            'tech': ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'NVDA', 'TSLA'],
            'finance': ['JPM', 'BAC', 'WFC', 'GS', 'MS', 'BRK-B'],
            'healthcare': ['JNJ', 'UNH', 'PFE', 'CVS', 'ABBV', 'MRK'],
            'energy': ['XOM', 'CVX', 'COP', 'SLB', 'EOG', 'PSX'],
            'consumer': ['WMT', 'PG', 'KO', 'PEP', 'MCD', 'NKE'],
            'crypto': ['BTC-USD', 'ETH-USD', 'BNB-USD', 'XRP-USD', 'ADA-USD', 'DOGE-USD'],
        }
    
    def get_location_info(self, location_str: str) -> Tuple[Optional[dict], Optional[str]]:
        """Get detailed location information"""
        cache_key = f"location_{location_str}"
        
        if cache_key in self.location_cache:
            return self.location_cache[cache_key]
        
        try:
            location = self.geolocator.geocode(location_str)
            if not location:
                return None, None
            
            # Get detailed location info
            location_details = self.geolocator.reverse(f"{location.latitude},{location.longitude}", language='en')
            
            address = location_details.raw.get('address', {})
            state = address.get('state', '').lower()
            country_code = address.get('country_code', '').lower()
            
            location_info = {
                'address': location.address,
                'latitude': location.latitude,
                'longitude': location.longitude,
                'city': address.get('city', address.get('town', '')),
                'state': state,
                'country': address.get('country', ''),
                'country_code': country_code,
                'timezone': self._get_timezone(location.latitude, location.longitude),
            }
            
            # Determine region
            region = self._determine_region(country_code, state)
            
            result = (location_info, region)
            self.location_cache[cache_key] = result
            
            return result
            
        except Exception as e:
            logger.error(f"Error geocoding location {location_str}: {e}")
            return None, None
    
    def _determine_region(self, country_code: str, state: str = None) -> str:
        """Determine market region from country code"""
        if country_code == 'us':
            return 'us'
        elif country_code in ['gb', 'uk']:
            return 'uk'
        elif country_code in ['de', 'fr', 'es', 'it', 'nl', 'be', 'at', 'ch']:
            return 'eu'
        elif country_code in ['jp', 'cn', 'hk', 'sg', 'kr', 'tw']:
            return 'asia'
        else:
            return 'global'
    
    def _get_timezone(self, lat: float, lon: float) -> str:
        """Get timezone for coordinates"""
        try:
            from timezonefinder import TimezoneFinder
            tf = TimezoneFinder()
            return tf.timezone_at(lat=lat, lng=lon) or 'UTC'
        except:
            return 'UTC'
    
    async def fetch_weather(self, location: str, extended_forecast: bool = True) -> dict:
        """Fetch weather data with extended forecast"""
        cache_key = f"weather_{location}_{extended_forecast}"
        
        # Check cache
        if self._is_cache_valid(cache_key, 'weather'):
            return self.cache[cache_key]['data']
        
        try:
            location_info, region = self.get_location_info(location)
            
            # Use python-weather for basic data
            async with python_weather.Client(unit=python_weather.IMPERIAL) as client:
                weather = await client.get(location)
                
                current_temp = getattr(weather, "temperature", 72)
                current_condition = getattr(weather, "description", "Partly Cloudy")
                wind_speed = getattr(weather, "wind_speed", 10)
                humidity = getattr(weather, "humidity", 65)
                
                weather_data = {
                    'location': location,
                    'location_info': location_info,
                    'current': {
                        'temperature': current_temp,
                        'condition': current_condition,
                        'feels_like': current_temp - 2,
                        'humidity': humidity,
                        'wind_speed': wind_speed,
                        'wind_direction': getattr(weather, 'wind_direction', 'N'),
                        'pressure': getattr(weather, 'pressure', 1013),
                        'visibility': getattr(weather, 'visibility', 10),
                        'uv_index': getattr(weather, 'uv_index', 5),
                    },
                    'forecast': [],
                    'hourly': [],
                    'alerts': [],
                    'timestamp': datetime.now().isoformat(),
                }
                
                # Extended forecast
                if extended_forecast and hasattr(weather, 'daily_forecasts'):
                    for idx, daily in enumerate(list(weather.daily_forecasts)[:7]):
                        weather_data['forecast'].append({
                            'date': daily.date.strftime("%Y-%m-%d"),
                            'day_name': daily.date.strftime("%A"),
                            'high_temp': getattr(daily, 'highest_temperature', current_temp + 5),
                            'low_temp': getattr(daily, 'lowest_temperature', current_temp - 5),
                            'condition': getattr(daily, 'description', current_condition),
                            'precipitation': getattr(daily, 'precipitation', 0),
                            'humidity': getattr(daily, 'humidity', humidity),
                            'wind_speed': getattr(daily, 'wind_speed', wind_speed),
                            'sunrise': daily.sunrise.strftime("%I:%M %p") if hasattr(daily, "sunrise") else "6:30 AM",
                            'sunset': daily.sunset.strftime("%I:%M %p") if hasattr(daily, "sunset") else "7:30 PM",
                        })
                
                # Cache the result
                self._update_cache(cache_key, weather_data, 'weather')
                return weather_data
                
        except Exception as e:
            logger.error(f"Error fetching weather for {location}: {e}")
            return self._get_default_weather(location)
    
    def fetch_stocks(self, symbols: List[str] = None, categories: List[str] = None, 
                    location: str = None, include_indices: bool = True) -> dict:
        """Fetch stock market data"""
        # Determine which stocks to fetch
        stock_list = []
        
        if symbols:
            stock_list.extend(symbols)
        
        if categories:
            for category in categories:
                if category in self.stock_categories:
                    stock_list.extend(self.stock_categories[category])
        
        # Add regional indices if location provided
        if location and include_indices:
            _, region = self.get_location_info(location)
            if region and region in self.market_indices:
                stock_list.extend(self.market_indices[region])
        
        # Default to popular tech stocks if nothing specified
        if not stock_list:
            stock_list = self.stock_categories['tech'][:5]
        
        # Remove duplicates
        stock_list = list(dict.fromkeys(stock_list))
        
        # Check cache
        cache_key = f"stocks_{','.join(sorted(stock_list))}"
        if self._is_cache_valid(cache_key, 'stocks'):
            return self.cache[cache_key]['data']
        
        try:
            stocks_data = {
                'stocks': [],
                'indices': [],
                'timestamp': datetime.now().isoformat(),
            }
            
            # Fetch data for all symbols
            tickers = yf.Tickers(' '.join(stock_list))
            
            for symbol in stock_list:
                try:
                    ticker = tickers.tickers[symbol]
                    info = ticker.info
                    history = ticker.history(period='1d', interval='1m')
                    
                    if not history.empty:
                        current_price = history['Close'].iloc[-1]
                        prev_close = info.get('previousClose', current_price)
                        change = current_price - prev_close
                        change_percent = (change / prev_close) * 100 if prev_close else 0
                        
                        stock_data = {
                            'symbol': symbol,
                            'name': info.get('longName', info.get('shortName', symbol)),
                            'price': round(current_price, 2),
                            'change': round(change, 2),
                            'change_percent': round(change_percent, 2),
                            'volume': info.get('volume', 0),
                            'market_cap': info.get('marketCap', 0),
                            'pe_ratio': info.get('trailingPE'),
                            'day_high': info.get('dayHigh'),
                            'day_low': info.get('dayLow'),
                            '52_week_high': info.get('fiftyTwoWeekHigh'),
                            '52_week_low': info.get('fiftyTwoWeekLow'),
                            'type': 'index' if symbol.startswith('^') else 'stock',
                        }
                        
                        if stock_data['type'] == 'index':
                            stocks_data['indices'].append(stock_data)
                        else:
                            stocks_data['stocks'].append(stock_data)
                            
                except Exception as e:
                    logger.error(f"Error fetching data for {symbol}: {e}")
            
            # Cache the result
            self._update_cache(cache_key, stocks_data, 'stocks')
            return stocks_data
            
        except Exception as e:
            logger.error(f"Error fetching stocks: {e}")
            return {'stocks': [], 'indices': [], 'timestamp': datetime.now().isoformat()}
    
    def fetch_news(self, location: str, topics: List[str] = ['general'], 
                  max_articles: int = 50) -> dict:
        """Fetch location-aware news"""
        articles = self.news_fetcher.get_location_news(location, topics, max_articles)
        
        return {
            'articles': articles,
            'location': location,
            'topics': topics,
            'timestamp': datetime.now().isoformat(),
        }
    
    def fetch_air_quality(self, location: str) -> dict:
        """Fetch air quality data"""
        cache_key = f"air_quality_{location}"
        
        if self._is_cache_valid(cache_key, 'air_quality'):
            return self.cache[cache_key]['data']
        
        try:
            location_info, _ = self.get_location_info(location)
            if not location_info:
                return self._get_default_air_quality()
            
            # Use OpenWeather Air Pollution API if available
            if self.api_keys.get('openweather'):
                url = f"https://api.openweathermap.org/data/2.5/air_pollution"
                params = {
                    'lat': location_info['latitude'],
                    'lon': location_info['longitude'],
                    'appid': self.api_keys['openweather'],
                }
                
                response = requests.get(url, params=params, timeout=10)
                if response.status_code == 200:
                    data = response.json()
                    aqi_data = data['list'][0]
                    
                    air_quality = {
                        'location': location,
                        'aqi': aqi_data['main']['aqi'],
                        'aqi_label': ['Good', 'Fair', 'Moderate', 'Poor', 'Very Poor'][aqi_data['main']['aqi'] - 1],
                        'components': aqi_data['components'],
                        'timestamp': datetime.now().isoformat(),
                    }
                    
                    self._update_cache(cache_key, air_quality, 'air_quality')
                    return air_quality
            
            # Fallback to mock data
            return self._get_default_air_quality()
            
        except Exception as e:
            logger.error(f"Error fetching air quality for {location}: {e}")
            return self._get_default_air_quality()
    
    def fetch_traffic(self, location: str) -> dict:
        """Fetch traffic information"""
        cache_key = f"traffic_{location}"
        
        if self._is_cache_valid(cache_key, 'traffic'):
            return self.cache[cache_key]['data']
        
        # This would integrate with Google Maps or similar API
        # For now, return mock data
        traffic_data = {
            'location': location,
            'overall_status': 'moderate',
            'incidents': [],
            'congestion_level': 3,  # 1-5 scale
            'timestamp': datetime.now().isoformat(),
        }
        
        self._update_cache(cache_key, traffic_data, 'traffic')
        return traffic_data
    
    def fetch_events(self, location: str, categories: List[str] = None) -> dict:
        """Fetch local events"""
        cache_key = f"events_{location}_{'_'.join(categories or ['all'])}"
        
        if self._is_cache_valid(cache_key, 'events'):
            return self.cache[cache_key]['data']
        
        # This would integrate with eventbrite, meetup, or similar APIs
        # For now, return mock data
        events_data = {
            'location': location,
            'events': [],
            'categories': categories or ['all'],
            'timestamp': datetime.now().isoformat(),
        }
        
        self._update_cache(cache_key, events_data, 'events')
        return events_data
    
    def _is_cache_valid(self, cache_key: str, content_type: str) -> bool:
        """Check if cached data is still valid"""
        if cache_key not in self.cache:
            return False
        
        cached_data = self.cache[cache_key]
        ttl = self.cache_ttl.get(content_type, 3600)
        
        return time.time() - cached_data['cached_at'] < ttl
    
    def _update_cache(self, cache_key: str, data: Any, content_type: str):
        """Update cache with new data"""
        self.cache[cache_key] = {
            'data': data,
            'cached_at': time.time(),
            'content_type': content_type,
        }
    
    def _get_default_weather(self, location: str) -> dict:
        """Return default weather data"""
        return {
            'location': location,
            'current': {
                'temperature': 72,
                'condition': 'Partly Cloudy',
                'feels_like': 70,
                'humidity': 65,
                'wind_speed': 10,
                'wind_direction': 'NW',
                'pressure': 1013,
                'visibility': 10,
                'uv_index': 5,
            },
            'forecast': [],
            'hourly': [],
            'alerts': [],
            'timestamp': datetime.now().isoformat(),
        }
    
    def _get_default_air_quality(self) -> dict:
        """Return default air quality data"""
        return {
            'aqi': 2,
            'aqi_label': 'Fair',
            'components': {
                'co': 230.31,
                'no': 0.02,
                'no2': 3.55,
                'o3': 70.91,
                'so2': 0.94,
                'pm2_5': 8.35,
                'pm10': 10.52,
                'nh3': 0.49,
            },
            'timestamp': datetime.now().isoformat(),
        }
    
    # Async wrapper for weather
    def get_weather(self, location: str, extended_forecast: bool = True) -> dict:
        """Synchronous wrapper for async weather fetch"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(self.fetch_weather(location, extended_forecast))
        finally:
            loop.close()