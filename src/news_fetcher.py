"""
Location-aware News Fetcher for InfoHUD
Fetches news based on location and topic preferences
"""

import os
import json
import time
import hashlib
import logging
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from bs4 import BeautifulSoup
import feedparser
from geopy.geocoders import Nominatim
from geopy.distance import geodesic

logger = logging.getLogger(__name__)

class LocationNewsFecher:
    def __init__(self):
        self.cache = {}
        self.cache_ttl = 1800  # 30 minutes
        self.location_cache = {}
        self.geolocator = Nominatim(user_agent="infohud-news-fetcher")
        
        # News sources by region and topic
        self.news_sources = {
            'global': {
                'tech': [
                    {'name': 'TechCrunch', 'url': 'https://techcrunch.com/feed/', 'type': 'rss'},
                    {'name': 'The Verge', 'url': 'https://www.theverge.com/rss/index.xml', 'type': 'rss'},
                    {'name': 'Ars Technica', 'url': 'https://feeds.arstechnica.com/arstechnica/index', 'type': 'rss'},
                    {'name': 'Wired', 'url': 'https://www.wired.com/feed/rss', 'type': 'rss'},
                    {'name': 'Hacker News', 'url': 'https://news.ycombinator.com/rss', 'type': 'rss'},
                ],
                'politics': [
                    {'name': 'Reuters Politics', 'url': 'https://www.reutersagency.com/feed/?taxonomy=best-topics&post_type=best', 'type': 'rss'},
                    {'name': 'BBC Politics', 'url': 'https://feeds.bbci.co.uk/news/politics/rss.xml', 'type': 'rss'},
                    {'name': 'Politico', 'url': 'https://www.politico.com/rss/politicopicks.xml', 'type': 'rss'},
                ],
                'business': [
                    {'name': 'Bloomberg', 'url': 'https://feeds.bloomberg.com/markets/news.rss', 'type': 'rss'},
                    {'name': 'Financial Times', 'url': 'https://www.ft.com/?format=rss', 'type': 'rss'},
                    {'name': 'WSJ Business', 'url': 'https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml', 'type': 'rss'},
                ],
                'general': [
                    {'name': 'BBC News', 'url': 'https://feeds.bbci.co.uk/news/rss.xml', 'type': 'rss'},
                    {'name': 'Reuters', 'url': 'https://www.reutersagency.com/feed/?best-topics&post_type=best', 'type': 'rss'},
                    {'name': 'Associated Press', 'url': 'https://apnews.com/apf-topnews', 'type': 'rss'},
                ],
                'science': [
                    {'name': 'Science Daily', 'url': 'https://www.sciencedaily.com/rss/all.xml', 'type': 'rss'},
                    {'name': 'Nature', 'url': 'https://www.nature.com/nature.rss', 'type': 'rss'},
                    {'name': 'NASA', 'url': 'https://www.nasa.gov/rss/dyn/breaking_news.rss', 'type': 'rss'},
                ],
                'entertainment': [
                    {'name': 'Entertainment Weekly', 'url': 'https://ew.com/feed/', 'type': 'rss'},
                    {'name': 'Variety', 'url': 'https://variety.com/feed/', 'type': 'rss'},
                    {'name': 'Rolling Stone', 'url': 'https://www.rollingstone.com/feed/', 'type': 'rss'},
                ],
                'sports': [
                    {'name': 'ESPN', 'url': 'https://www.espn.com/espn/rss/news', 'type': 'rss'},
                    {'name': 'Sports Illustrated', 'url': 'https://www.si.com/rss/si_topstories.rss', 'type': 'rss'},
                    {'name': 'BBC Sport', 'url': 'https://feeds.bbci.co.uk/sport/rss.xml', 'type': 'rss'},
                ],
            },
            'us': {
                'local': [
                    {'name': 'USA Today', 'url': 'https://rssfeeds.usatoday.com/usatoday-NewsTopStories', 'type': 'rss'},
                    {'name': 'NPR News', 'url': 'https://feeds.npr.org/1001/rss.xml', 'type': 'rss'},
                ],
                'tech': [
                    {'name': 'Silicon Valley Business Journal', 'url': 'https://www.bizjournals.com/sanjose/feed.rss', 'type': 'rss'},
                ],
            },
            'uk': {
                'local': [
                    {'name': 'The Guardian UK', 'url': 'https://www.theguardian.com/uk/rss', 'type': 'rss'},
                    {'name': 'The Independent', 'url': 'https://www.independent.co.uk/rss', 'type': 'rss'},
                ],
            },
        }
        
        # State/region specific news sources (US)
        self.regional_sources = {
            'washington': [
                {'name': 'Seattle Times', 'url': 'https://www.seattletimes.com/feed/', 'type': 'rss'},
                {'name': 'KOMO News', 'url': 'https://komonews.com/feeds/rssFeed', 'type': 'rss'},
            ],
            'california': [
                {'name': 'LA Times', 'url': 'https://www.latimes.com/local/rss2.0.xml', 'type': 'rss'},
                {'name': 'SF Chronicle', 'url': 'https://www.sfchronicle.com/rss/feed/Top-News-735.php', 'type': 'rss'},
            ],
            'new york': [
                {'name': 'NY Times Local', 'url': 'https://rss.nytimes.com/services/xml/rss/nyt/NYRegion.xml', 'type': 'rss'},
                {'name': 'NY Post', 'url': 'https://nypost.com/feed/', 'type': 'rss'},
            ],
            'texas': [
                {'name': 'Dallas News', 'url': 'https://www.dallasnews.com/feed/', 'type': 'rss'},
                {'name': 'Houston Chronicle', 'url': 'https://www.houstonchronicle.com/rss/feed/News-270.php', 'type': 'rss'},
            ],
        }
    
    def get_location_info(self, location_str: str) -> Tuple[Optional[dict], Optional[str]]:
        """Get location details and determine region"""
        cache_key = f"location_{location_str}"
        
        if cache_key in self.location_cache:
            return self.location_cache[cache_key]
        
        try:
            # Geocode the location
            location = self.geolocator.geocode(location_str)
            if not location:
                return None, None
            
            # Get detailed location info
            location_details = self.geolocator.reverse(f"{location.latitude},{location.longitude}", language='en')
            
            # Extract region info
            address = location_details.raw.get('address', {})
            state = address.get('state', '').lower()
            country_code = address.get('country_code', '').lower()
            
            location_info = {
                'address': location.address,
                'latitude': location.latitude,
                'longitude': location.longitude,
                'city': address.get('city', ''),
                'state': state,
                'country': address.get('country', ''),
                'country_code': country_code,
            }
            
            # Determine region for news sources
            region = None
            if country_code == 'us' and state:
                region = state
            elif country_code in ['gb', 'uk']:
                region = 'uk'
            else:
                region = country_code
            
            result = (location_info, region)
            self.location_cache[cache_key] = result
            
            return result
            
        except Exception as e:
            logger.error(f"Error geocoding location {location_str}: {e}")
            return None, None
    
    def get_news_sources(self, location: str, topics: List[str]) -> List[dict]:
        """Get relevant news sources based on location and topics"""
        location_info, region = self.get_location_info(location)
        
        sources = []
        
        # Always include global sources for requested topics
        for topic in topics:
            if topic in self.news_sources['global']:
                sources.extend(self.news_sources['global'][topic])
        
        # Add regional sources if available
        if region:
            # Check country-level sources
            if region in self.news_sources:
                for topic in topics:
                    if topic in self.news_sources[region]:
                        sources.extend(self.news_sources[region][topic])
                
                # Always add local news for the region
                if 'local' in self.news_sources[region]:
                    sources.extend(self.news_sources[region]['local'])
            
            # Check state/region-specific sources (US)
            if region in self.regional_sources:
                sources.extend(self.regional_sources[region])
        
        # Remove duplicates while preserving order
        seen = set()
        unique_sources = []
        for source in sources:
            key = source['url']
            if key not in seen:
                seen.add(key)
                unique_sources.append(source)
        
        return unique_sources
    
    def fetch_rss_news(self, source: dict, max_articles: int = 10) -> List[dict]:
        """Fetch news from an RSS feed"""
        try:
            feed = feedparser.parse(source['url'])
            
            articles = []
            for entry in feed.entries[:max_articles]:
                # Extract publication date
                pub_date = None
                if hasattr(entry, 'published_parsed'):
                    pub_date = datetime.fromtimestamp(time.mktime(entry.published_parsed))
                elif hasattr(entry, 'updated_parsed'):
                    pub_date = datetime.fromtimestamp(time.mktime(entry.updated_parsed))
                else:
                    pub_date = datetime.now()
                
                # Extract description
                description = ''
                if hasattr(entry, 'summary'):
                    description = BeautifulSoup(entry.summary, 'html.parser').get_text()[:200] + '...'
                
                article = {
                    'title': entry.title,
                    'url': entry.link,
                    'source': source['name'],
                    'description': description,
                    'published': pub_date.isoformat(),
                    'timestamp': pub_date.timestamp(),
                }
                
                articles.append(article)
            
            return articles
            
        except Exception as e:
            logger.error(f"Error fetching RSS from {source['name']}: {e}")
            return []
    
    def get_location_news(self, location: str, topics: List[str] = ['general'], 
                         max_articles: int = 50, cache_radius_km: float = 50.0) -> List[dict]:
        """
        Get news for a specific location and topics
        
        Args:
            location: Location string (e.g., "Seattle, WA")
            topics: List of topics (tech, politics, business, general, science, entertainment, sports)
            max_articles: Maximum number of articles to return
            cache_radius_km: Radius in km to consider locations as "same area" for caching
        """
        
        # Check if we have cached news for this area
        cache_key = self._get_area_cache_key(location, topics, cache_radius_km)
        
        if cache_key in self.cache:
            cached_data = self.cache[cache_key]
            if time.time() - cached_data['timestamp'] < self.cache_ttl:
                logger.info(f"Returning cached news for {location} area")
                return cached_data['articles']
        
        # Get relevant news sources
        sources = self.get_news_sources(location, topics)
        logger.info(f"Fetching news from {len(sources)} sources for {location}")
        
        # Fetch news from all sources
        all_articles = []
        for source in sources:
            if source['type'] == 'rss':
                articles = self.fetch_rss_news(source)
                all_articles.extend(articles)
        
        # Sort by timestamp (newest first)
        all_articles.sort(key=lambda x: x['timestamp'], reverse=True)
        
        # Limit to max_articles
        all_articles = all_articles[:max_articles]
        
        # Cache the results
        self.cache[cache_key] = {
            'articles': all_articles,
            'timestamp': time.time(),
            'location': location,
            'topics': topics,
        }
        
        return all_articles
    
    def _get_area_cache_key(self, location: str, topics: List[str], radius_km: float) -> str:
        """Generate cache key for an area"""
        location_info, _ = self.get_location_info(location)
        
        if location_info:
            # Round coordinates to create area buckets
            # Each degree of latitude is ~111km
            lat_bucket = round(location_info['latitude'] * (111 / radius_km)) / (111 / radius_km)
            lon_bucket = round(location_info['longitude'] * (111 / radius_km)) / (111 / radius_km)
            
            area_key = f"{lat_bucket:.2f},{lon_bucket:.2f}"
        else:
            # Fallback to location string
            area_key = location.lower().replace(' ', '_')
        
        topics_key = '_'.join(sorted(topics))
        return f"news_{area_key}_{topics_key}"
    
    def find_nearby_cached_news(self, location: str, topics: List[str], 
                               radius_km: float = 50.0) -> Optional[List[dict]]:
        """Find cached news from nearby locations"""
        location_info, _ = self.get_location_info(location)
        if not location_info:
            return None
        
        current_coords = (location_info['latitude'], location_info['longitude'])
        
        # Check all cached entries
        for cache_key, cached_data in self.cache.items():
            if not cache_key.startswith('news_'):
                continue
            
            # Check if cache is still valid
            if time.time() - cached_data['timestamp'] >= self.cache_ttl:
                continue
            
            # Check if topics match
            if set(topics) != set(cached_data.get('topics', [])):
                continue
            
            # Check distance
            cached_location = cached_data.get('location')
            if cached_location:
                cached_info, _ = self.get_location_info(cached_location)
                if cached_info:
                    cached_coords = (cached_info['latitude'], cached_info['longitude'])
                    distance = geodesic(current_coords, cached_coords).km
                    
                    if distance <= radius_km:
                        logger.info(f"Found cached news from {cached_location} ({distance:.1f}km away)")
                        return cached_data['articles']
        
        return None