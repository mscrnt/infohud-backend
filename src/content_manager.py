import os
import json
import time
from datetime import datetime, timedelta
import yfinance as yf
import python_weather
import asyncio
from bs4 import BeautifulSoup
import requests
from typing import Dict, List, Any

class ContentManager:
    def __init__(self):
        self.cache_dir = os.path.join(os.path.dirname(__file__), '..', 'cache')
        os.makedirs(self.cache_dir, exist_ok=True)
        
        self.content_types = ['weather', 'stocks', 'news', 'images']
        self.current_index = 0
        self.cache = {}
        self.cache_ttl = {
            'weather': 3600,  # 1 hour
            'stocks': 300,    # 5 minutes
            'news': 1800,     # 30 minutes
            'images': 60      # 1 minute (to pick up new uploads quickly)
        }
        self.custom_news_feeds = {}
    
    def get_next_content(self, current_type):
        """Get the next content type in rotation"""
        try:
            current_index = self.content_types.index(current_type)
            next_index = (current_index + 1) % len(self.content_types)
            return self.content_types[next_index]
        except ValueError:
            return self.content_types[0]
    
    def refresh_content(self, content_type='all'):
        """Force refresh content cache"""
        if content_type == 'all':
            for ct in self.content_types:
                self._clear_cache(ct)
        else:
            self._clear_cache(content_type)
    
    def get_weather_data(self, location='Seattle, WA'):
        """Fetch weather data"""
        cache_key = f'weather_{location.replace(" ", "_").replace(",", "")}'
        
        # Check cache
        if self._is_cache_valid(cache_key):
            return self.cache[cache_key]['data']
        
        try:
            # Run async weather fetch
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            data = loop.run_until_complete(self._fetch_weather_async(location))
            loop.close()
            
            # Cache the data
            self._update_cache(cache_key, data)
            return data
        except Exception as e:
            print(f"Error fetching weather: {e}")
            return self._get_default_weather()
    
    async def _fetch_weather_async(self, location):
        """Async weather fetch with 3-day forecast"""
        try:
            async with python_weather.Client(unit=python_weather.IMPERIAL) as client:
                weather = await client.get(location)
                
                # Get current weather
                current_temp = getattr(weather, "temperature", 72)
                current_condition = getattr(weather, "description", "Partly Cloudy")
                wind_speed = getattr(weather, "wind_speed", 10)
                humidity = getattr(weather, "humidity", 65)
                
                # Prepare weather data with forecast
                weather_data = {
                    'temperature': current_temp,
                    'condition': current_condition,
                    'feels_like': current_temp - 2,  # Simple approximation
                    'humidity': humidity,
                    'wind_speed': wind_speed,
                    'location': location,
                    'timestamp': datetime.now().isoformat(),
                    'forecast': []
                }
                
                # Extract 3-day forecast
                try:
                    forecast_days = []
                    if hasattr(weather, 'daily_forecasts'):
                        forecast_days = list(weather.daily_forecasts)[:3]
                    elif hasattr(weather, '__iter__'):
                        # Try iterating if it's iterable
                        for idx, daily in enumerate(weather):
                            if idx >= 3:
                                break
                            forecast_days.append(daily)
                    
                    for daily in forecast_days:
                        daily_forecast = {
                            'date': daily.date.strftime("%A") if hasattr(daily, "date") else "Unknown",
                            'high_temp': getattr(daily, 'highest_temperature', current_temp + 5),
                            'low_temp': getattr(daily, 'lowest_temperature', current_temp - 5),
                            'condition': getattr(daily, 'description', current_condition),
                            'sunrise': daily.sunrise.strftime("%I:%M %p") if hasattr(daily, "sunrise") and daily.sunrise else "6:30 AM",
                            'sunset': daily.sunset.strftime("%I:%M %p") if hasattr(daily, "sunset") and daily.sunset else "7:30 PM",
                            'moon_phase': daily.moon_phase.name if hasattr(daily, 'moon_phase') else 'WAXING_CRESCENT',
                            'moon_illumination': getattr(daily, 'moon_illumination', 50)
                        }
                        weather_data['forecast'].append(daily_forecast)
                except Exception as e:
                    print(f"Error extracting forecast: {e}")
                    # Add default forecast if extraction fails
                    for i in range(3):
                        date = (datetime.now() + timedelta(days=i)).strftime("%A")
                        weather_data['forecast'].append({
                            'date': date,
                            'high_temp': current_temp + 5,
                            'low_temp': current_temp - 5,
                            'condition': current_condition,
                            'sunrise': "6:30 AM",
                            'sunset': "7:30 PM",
                            'moon_phase': 'WAXING_CRESCENT',
                            'moon_illumination': 50 + (i * 10)
                        })
                
                return weather_data
        except Exception as e:
            print(f"Weather API error: {e}")
            # Return default values with forecast
            default_temp = 72
            weather_data = {
                'temperature': default_temp,
                'condition': 'Partly Cloudy',
                'feels_like': 70,
                'humidity': 65,
                'wind_speed': 10,
                'location': location,
                'timestamp': datetime.now().isoformat(),
                'forecast': []
            }
            
            # Add default 3-day forecast
            for i in range(3):
                date = (datetime.now() + timedelta(days=i)).strftime("%A")
                weather_data['forecast'].append({
                    'date': date,
                    'high_temp': default_temp + 5,
                    'low_temp': default_temp - 5,
                    'condition': 'Partly Cloudy',
                    'sunrise': "6:30 AM",
                    'sunset': "7:30 PM",
                    'moon_phase': 'WAXING_CRESCENT',
                    'moon_illumination': 50 + (i * 10)
                })
            
            return weather_data
    
    def get_stock_data(self, symbols=['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'NVDA']):
        """Fetch stock market data with shared caching across displays"""
        # Use a global cache for all stocks to share data between displays
        global_cache_key = 'global_stocks_cache'
        
        # Check if global cache exists and is valid
        if self._is_cache_valid(global_cache_key):
            all_stocks = self.cache[global_cache_key]['data']
            # Return only requested symbols from global cache
            requested_stocks = [s for s in all_stocks if s['symbol'] in symbols]
            
            # Check if all requested symbols are in cache
            if len(requested_stocks) == len(symbols):
                return requested_stocks
        
        # Get existing cached stocks or empty dict
        existing_stocks = {}
        if global_cache_key in self.cache and 'data' in self.cache[global_cache_key]:
            existing_stocks = {s['symbol']: s for s in self.cache[global_cache_key]['data']}
        
        # Determine which symbols need fresh data
        symbols_to_fetch = []
        current_time = time.time()
        
        for symbol in symbols:
            if symbol not in existing_stocks or not self._is_cache_valid(global_cache_key):
                symbols_to_fetch.append(symbol)
        
        # If no symbols need fetching, return from cache
        if not symbols_to_fetch:
            return [existing_stocks[s] for s in symbols]
        
        try:
            # Use yfinance download function which is more reliable
            if symbols_to_fetch:
                print(f"Fetching stock data for: {symbols_to_fetch}")
                
                # Check if we should use mock data
                use_mock = os.getenv('USE_MOCK_STOCKS', 'false').lower() == 'true'
                
                if use_mock:
                    print("Using mock stock data due to network restrictions")
                    # Return mock data
                    return self._get_default_stocks(symbols)
                
                # Try to download data for all symbols at once
                try:
                    data = yf.download(
                        tickers=' '.join(symbols_to_fetch),
                        period='2d',  # Get 2 days to calculate change
                        interval='1d',
                        group_by='ticker',
                        auto_adjust=True,
                        threads=True,
                        progress=False,
                        timeout=10
                    )
                    
                    if data.empty:
                        raise ValueError("No data returned from yfinance")
                        
                except Exception as e:
                    print(f"Download failed: {e}, using mock data")
                    # Use mock data as fallback
                    return self._get_default_stocks(symbols)
                
                new_stocks_data = []
                
                # Process each symbol
                for symbol in symbols_to_fetch:
                    try:
                        if data is not None and not data.empty:
                            # Try to use bulk download data
                            if len(symbols_to_fetch) == 1:
                                # Single symbol download returns data directly
                                symbol_data = data
                            else:
                                # Multiple symbols are grouped by ticker
                                symbol_data = data[symbol]
                            
                            # Get the last two days of data
                            if len(symbol_data) >= 2:
                                current_price = float(symbol_data['Close'].iloc[-1])
                                previous_close = float(symbol_data['Close'].iloc[-2])
                                
                                # Calculate change
                                change = current_price - previous_close
                                change_percent = (change / previous_close) * 100
                            else:
                                # Only one day of data
                                current_price = float(symbol_data['Close'].iloc[-1])
                                change = 0
                                change_percent = 0
                        else:
                            # Fallback: Try individual ticker
                            ticker = yf.Ticker(symbol)
                            
                            # Try fast_info first (doesn't use fc.yahoo.com)
                            try:
                                fast_info = ticker.fast_info
                                current_price = fast_info.get('lastPrice', 0)
                                previous_close = fast_info.get('previousClose', current_price)
                                
                                if previous_close and previous_close != 0:
                                    change = current_price - previous_close
                                    change_percent = (change / previous_close) * 100
                                else:
                                    change = 0
                                    change_percent = 0
                            except:
                                # Last resort: try history
                                hist = ticker.history(period='2d')
                                if not hist.empty:
                                    current_price = float(hist['Close'].iloc[-1])
                                    if len(hist) >= 2:
                                        previous_close = float(hist['Close'].iloc[-2])
                                        change = current_price - previous_close
                                        change_percent = (change / previous_close) * 100
                                    else:
                                        change = 0
                                        change_percent = 0
                                else:
                                    raise ValueError("No data available")
                        
                        # Try to get company name
                        try:
                            ticker = yf.Ticker(symbol)
                            # Don't use .info as it may fail, use string manipulation
                            company_name = symbol
                            # Common stock symbols to company names
                            name_map = {
                                'AAPL': 'Apple Inc.',
                                'GOOGL': 'Alphabet Inc.',
                                'MSFT': 'Microsoft Corporation',
                                'AMZN': 'Amazon.com Inc.',
                                'NVDA': 'NVIDIA Corporation',
                                'TSLA': 'Tesla, Inc.',
                                'META': 'Meta Platforms Inc.'
                            }
                            company_name = name_map.get(symbol, symbol)
                        except:
                            company_name = symbol
                    
                        new_stocks_data.append({
                            'symbol': symbol,
                            'name': company_name,
                            'price': round(current_price, 2),
                            'change': round(change, 2),
                            'change_percent': round(change_percent, 2),
                            'volume': 0  # Volume data would need separate fetch
                        })
                    except Exception as e:
                        print(f"Error processing data for {symbol}: {e}")
                        # Add placeholder data
                        new_stocks_data.append({
                            'symbol': symbol,
                            'name': symbol,
                            'price': 0,
                            'change': 0,
                            'change_percent': 0,
                            'volume': 0
                        })
            
            # Merge new data with existing cache
            for stock in new_stocks_data:
                existing_stocks[stock['symbol']] = stock
            
            # Convert back to list
            all_stocks_data = list(existing_stocks.values())
            
            # Update global cache (TTL is handled by _is_cache_valid)
            self._update_cache(global_cache_key, all_stocks_data)
            
            # Return only requested symbols
            return [s for s in all_stocks_data if s['symbol'] in symbols]
        except Exception as e:
            print(f"Error fetching stocks: {e}")
            return self._get_default_stocks(symbols)
    
    def get_news_data(self, sources=['nytimes']):
        """Fetch news headlines from specified sources"""
        cache_key = f'news_{"_".join(sources)}'
        
        # Check cache
        if self._is_cache_valid(cache_key):
            return self.cache[cache_key]['data']
        
        # Map of source names to RSS feeds
        rss_feeds = {
            'nytimes': 'https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml',
            'bbc': 'http://feeds.bbci.co.uk/news/rss.xml',
            'cnn': 'http://rss.cnn.com/rss/cnn_topstories.rss',
            'reuters': 'http://feeds.reuters.com/reuters/topNews',
            'hackernews': 'https://hnrss.org/frontpage'
        }
        
        # Add custom feeds if available
        if hasattr(self, 'custom_news_feeds') and self.custom_news_feeds:
            rss_feeds.update(self.custom_news_feeds)
        
        try:
            all_articles = []
            
            for source in sources:
                if source not in rss_feeds:
                    continue
                    
                try:
                    url = rss_feeds[source]
                    response = requests.get(url, timeout=10)
                    soup = BeautifulSoup(response.content, 'xml')
                    
                    for item in soup.find_all('item')[:5]:  # Get top 5 from each source
                        all_articles.append({
                            'title': item.title.text if item.title else 'No title',
                            'description': item.description.text if item.description else '',
                            'link': item.link.text if item.link else '',
                            'pubDate': item.pubDate.text if item.pubDate else '',
                            'source': source
                        })
                except Exception as e:
                    print(f"Error fetching news from {source}: {e}")
            
            # Sort by publication date if available
            all_articles = all_articles[:10]  # Limit to 10 total articles
            
            # Cache the data
            self._update_cache(cache_key, all_articles)
            return all_articles
        except Exception as e:
            print(f"Error fetching news: {e}")
            return self._get_default_news()
    
    def get_image_list(self, sources=['local'], display_id=None):
        """Get list of available images from specified sources"""
        cache_key = f'images_{"_".join(sources)}_{display_id or "all"}'

        # Check cache (shorter TTL for images to pick up new uploads)
        if self._is_cache_valid(cache_key):
            return self.cache[cache_key]['data']

        try:
            images = []

            for source in sources:
                if source == 'local' or source == 'display':
                    # Try to get display images from MinIO
                    try:
                        from image_storage import ImageStorage
                        image_storage = ImageStorage()
                        display_images = image_storage.list_display_images(display_id)
                    except Exception as e:
                        logger.warning(f"Could not access MinIO for display images: {e}")
                        display_images = []
                    
                    # Filter out .keep files and only include actual images
                    for img in display_images:
                        if not img['filename'].startswith('.keep'):
                            images.append({
                                'filename': img['filename'],
                                'path': None,  # Will be fetched from MinIO when needed
                                'url': img['url'],
                                'size': img['size'],
                                'source': 'display',
                                'object_name': img['object_name'],
                                'display_id': img['display_id']
                            })
                    
                    # Also include any default/sample images if no display images
                    assets_dir = os.path.join(os.path.dirname(__file__), '..', 'assets', 'images')
                    if os.path.exists(assets_dir) and len(images) == 0:
                        os.makedirs(assets_dir, exist_ok=True)
                        
                        for filename in os.listdir(assets_dir):
                            if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                                images.append({
                                    'filename': filename,
                                    'path': os.path.join(assets_dir, filename),
                                    'size': os.path.getsize(os.path.join(assets_dir, filename)),
                                    'source': 'local'
                                })
                elif source == 'unsplash':
                    # TODO: Implement Unsplash API integration
                    # For now, just continue
                    pass
                elif source == 'pexels':
                    # TODO: Implement Pexels API integration
                    pass
            
            # Cache the data
            self._update_cache(cache_key, images)
            return images
        except Exception as e:
            print(f"Error getting images: {e}")
            return []
    
    def _is_cache_valid(self, cache_key):
        """Check if cache is still valid"""
        if cache_key not in self.cache:
            return False
        
        cache_time = self.cache[cache_key]['timestamp']
        
        # Determine TTL based on cache key type
        if cache_key.startswith('weather'):
            ttl = self.cache_ttl['weather']
        elif cache_key.startswith('stocks'):
            ttl = self.cache_ttl['stocks']
        elif cache_key.startswith('news'):
            ttl = self.cache_ttl['news']
        elif cache_key.startswith('images'):
            ttl = self.cache_ttl['images']
        else:
            ttl = 300  # Default 5 minutes
        
        return (time.time() - cache_time) < ttl
    
    def _update_cache(self, cache_key, data):
        """Update cache with new data"""
        self.cache[cache_key] = {
            'timestamp': time.time(),
            'data': data
        }
    
    def _clear_cache(self, cache_key):
        """Clear specific cache"""
        if cache_key in self.cache:
            del self.cache[cache_key]
    
    def _get_default_weather(self):
        """Return default weather data with forecast"""
        weather_data = {
            'temperature': 72,
            'condition': 'Clear',
            'feels_like': 70,
            'humidity': 50,
            'wind_speed': 10,
            'location': 'Unknown',
            'timestamp': datetime.now().isoformat(),
            'forecast': []
        }
        
        # Add default 3-day forecast
        for i in range(3):
            date = (datetime.now() + timedelta(days=i)).strftime("%A")
            weather_data['forecast'].append({
                'date': date,
                'high_temp': 77,
                'low_temp': 67,
                'condition': 'Clear',
                'sunrise': "6:30 AM",
                'sunset': "7:30 PM",
                'moon_phase': 'WAXING_CRESCENT',
                'moon_illumination': 50 + (i * 10)
            })
        
        return weather_data
    
    def _get_default_stocks(self, symbols=['AAPL']):
        """Return default stock data with realistic mock values"""
        # Mock data with realistic prices
        mock_prices = {
            'AAPL': {'name': 'Apple Inc.', 'price': 224.31, 'change': 2.43, 'change_percent': 1.09},
            'GOOGL': {'name': 'Alphabet Inc.', 'price': 183.47, 'change': -1.23, 'change_percent': -0.67},
            'MSFT': {'name': 'Microsoft Corp.', 'price': 456.73, 'change': 3.21, 'change_percent': 0.71},
            'AMZN': {'name': 'Amazon.com Inc.', 'price': 225.57, 'change': -2.14, 'change_percent': -0.94},
            'NVDA': {'name': 'NVIDIA Corp.', 'price': 139.91, 'change': 4.56, 'change_percent': 3.37},
            'TSLA': {'name': 'Tesla, Inc.', 'price': 249.23, 'change': 5.67, 'change_percent': 2.33},
            'META': {'name': 'Meta Platforms', 'price': 595.94, 'change': -3.45, 'change_percent': -0.58}
        }
        
        default_data = []
        for symbol in symbols:
            if symbol in mock_prices:
                data = mock_prices[symbol]
                default_data.append({
                    'symbol': symbol,
                    'name': data['name'],
                    'price': data['price'],
                    'change': data['change'],
                    'change_percent': data['change_percent'],
                    'volume': 1234567  # Mock volume
                })
            else:
                default_data.append({
                    'symbol': symbol,
                    'name': symbol,
                    'price': 100.00,
                    'change': 0.00,
                    'change_percent': 0.00,
                    'volume': 0
                })
        return default_data
    
    def _get_default_news(self):
        """Return default news data"""
        return [
            {
                'title': 'No news available',
                'description': 'Unable to fetch news at this time',
                'link': '',
                'pubDate': datetime.now().isoformat()
            }
        ]