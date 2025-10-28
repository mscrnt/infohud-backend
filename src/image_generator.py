import os
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
import cairosvg
import io
from typing import Tuple, Optional
from display_profiles import get_display_profile, get_color_palette, supports_color, get_available_colors

class ImageGenerator:
    def __init__(self):
        self.cache_dir = os.path.join(os.path.dirname(__file__), '..', 'cache', 'images')
        self.assets_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'infohud', 'assets')
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # Default fonts - will try to use system fonts
        self.fonts = {
            'header': self._load_font(24),
            'title': self._load_font(20),
            'body': self._load_font(16),
            'small': self._load_font(14)
        }
        
        # Default color scheme (will be updated based on display type)
        self.colors = {
            'black': 0,
            'white': 255,
            'gray': 128
        }
        self.color_mode = 'mono'
        self.display_profile = None
    
    def _load_font(self, size):
        """Load font with fallback"""
        try:
            # Try to load DejaVu Sans first
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        except:
            try:
                # Fallback to default
                return ImageFont.truetype("arial.ttf", size)
            except:
                # Use default font
                return ImageFont.load_default()
    
    def _get_color(self, color_name):
        """Get color value appropriate for current color mode"""
        if self.color_mode == 'mono':
            # Map color names to grayscale values
            if color_name == 'white':
                return 255
            elif color_name == 'black':
                return 0
            elif color_name == 'gray':
                return 128
            else:
                return 0  # Default to black
        else:
            return self.colors.get(color_name, (0, 0, 0))
    
    def get_image(self, content_type: str, resolution: str = "400x600", display_config: dict = None, no_header: bool = False) -> str:
        """Generate or retrieve cached image for content type"""
        # Parse resolution
        width, height = map(int, resolution.split('x'))
        
        # Import content manager here to avoid circular import
        from content_manager import ContentManager
        content_manager = ContentManager()
        
        # Use display config if provided
        config = display_config or {}
        
        # Get display profile
        display_type = config.get('display_type', 'waveshare_4in0e')
        self.display_profile = get_display_profile(display_type, resolution)
        self.color_mode = self.display_profile['color_mode']
        
        # Update colors based on display capabilities
        if self.color_mode == '6color':
            self.colors = {
                'black': (0, 0, 0),
                'white': (255, 255, 255),
                'gray': (128, 128, 128),
                'red': (255, 0, 0),
                'yellow': (255, 255, 0),
                'blue': (0, 0, 255),
                'green': (0, 255, 0)
            }
        elif self.color_mode == '3color':
            self.colors = {
                'black': (0, 0, 0),
                'white': (255, 255, 255),
                'gray': (128, 128, 128),
                'red': (255, 0, 0)
            }
        else:
            self.colors = {
                'black': 0,
                'white': 255,
                'gray': 128
            }
        
        # Extract header info if available
        header_info = config.get('header_info', {})
        if header_info:
            print(f"DEBUG: Using header info: {header_info}")
        
        # Check orientation
        orientation = config.get('orientation', 'auto')
        
        # Use the provided dimensions directly - no rotation needed
        # The client handles the rotation for display
        work_width = width
        work_height = height
        final_rotate = 0  # Don't rotate - let client handle display orientation
        
        # Generate image based on content type
        if content_type == 'weather':
            # Get weather with location awareness
            display_location = config.get('location', 'Seattle, WA')
            weather_location = config.get('content', {}).get('weather', {}).get('location') or display_location
            data = content_manager.get_weather_data(location=weather_location)
            image_path = self._generate_weather_image(data, (work_width, work_height), orientation, no_header, header_info)

        elif content_type == 'stocks':
            # Get stocks data
            symbols = config.get('content', {}).get('stocks', {}).get('symbols', ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA'])
            data = content_manager.get_stock_data(symbols=symbols)
            image_path = self._generate_stocks_image(data, (work_width, work_height), orientation, no_header, header_info)

        elif content_type == 'news':
            # Get news data
            sources = config.get('content', {}).get('news', {}).get('sources', ['nytimes'])
            data = content_manager.get_news_data(sources=sources)
            image_path = self._generate_news_image(data, (work_width, work_height), orientation, no_header, header_info)
            
        elif content_type == 'images':
            # Get images from display-specific sources
            image_sources = config.get('content', {}).get('images', {}).get('sources', ['display'])
            display_id = config.get('display_id')
            images = content_manager.get_image_list(sources=image_sources, display_id=display_id)
            if images:
                # Randomly select an image from available images
                import random
                selected_image = random.choice(images)
                image_path = self._generate_display_image(selected_image, (work_width, work_height), orientation, no_header, header_info)
            else:
                # No images available, show blank with message
                image_path = self._generate_blank_image((work_width, work_height), orientation, no_header, header_info)
        else:
            # Default blank image
            image_path = self._generate_blank_image((work_width, work_height), orientation, no_header, header_info)
        
        return image_path
    
    def create_flash_message(self, message: str, resolution: str = "400x600") -> str:
        """Create a flash message image"""
        width, height = map(int, resolution.split('x'))
        
        # Create new image based on color mode
        if self.color_mode == 'mono':
            img = Image.new('L', (width, height), self._get_color('white'))
        else:
            img = Image.new('RGB', (width, height), self._get_color('white'))
        draw = ImageDraw.Draw(img)
        
        # Draw border
        draw.rectangle([(10, 10), (width-10, height-10)], outline=self._get_color('black'), width=3)
        
        # Draw message
        font = self.fonts['title']
        
        # Word wrap the message
        lines = self._wrap_text(message, font, width - 40)
        
        # Calculate total height
        line_height = 30
        total_height = len(lines) * line_height
        start_y = (height - total_height) // 2
        
        # Draw each line
        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font)
            text_width = bbox[2] - bbox[0]
            x = (width - text_width) // 2
            y = start_y + (i * line_height)
            draw.text((x, y), line, font=font, fill=self._get_color('black'))
        
        # Save image
        filename = f"flash_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join(self.cache_dir, filename)
        img.save(filepath)
        
        return filepath
    
    def _generate_weather_image(self, weather_data: dict, size: Tuple[int, int], orientation: str = 'portrait', no_header: bool = False, header_info: dict = None) -> str:
        """Generate 3-day weather forecast image - optimized for landscape"""
        width, height = size
        
        # Create image based on color mode  
        if self.color_mode == '6color':
            img = Image.new('RGB', (width, height), self._get_color('white'))
        elif self.color_mode == '3color':
            img = Image.new('RGB', (width, height), self._get_color('white'))
        else:
            img = Image.new('L', (width, height), self._get_color('white'))
        
        draw = ImageDraw.Draw(img)
        
        # Draw header
        if not no_header:
            self._draw_header(draw, width, orientation, header_info)
        
        # Check if we have forecast data
        has_forecast = 'forecast' in weather_data and len(weather_data.get('forecast', [])) >= 3
        
        if orientation == 'landscape' and has_forecast:
            # 3-Day Forecast Layout for Landscape
            header_height = 0 if no_header else 62
            content_start_y = header_height + 10
            
            # Title
            title_font = self._load_font(20)
            title_text = "3-Day Forecast"
            bbox = draw.textbbox((0, 0), title_text, font=title_font)
            title_width = bbox[2] - bbox[0]
            draw.text(((width - title_width) // 2, content_start_y), title_text, font=title_font, fill=self._get_color('black'))
            
            # Column layout
            num_columns = 3
            col_width = (width - 80) // num_columns
            col_spacing = 20
            total_table_width = (col_width * num_columns) + (col_spacing * (num_columns - 1))
            table_start_x = (width - total_table_width) // 2
            
            # Fonts
            day_font = self._load_font(22)
            temp_font = self._load_font(18)
            small_font = self._load_font(14)
            
            # Background color for columns (use appropriate colors for display type)
            if self.color_mode == '6color':
                # For 6-color ePaper, use white background with colored borders
                panel_color = self._get_color('white')
                border_color = self._get_color('blue')
                use_colored_border = True
            elif self.color_mode == '3color':
                # Use white background for 3-color displays
                panel_color = self._get_color('white')
                border_color = self._get_color('black')
                use_colored_border = False
            else:
                # Use light gray for mono displays
                panel_color = 220  # Light gray
                border_color = self._get_color('black')
                use_colored_border = False
            
            for i, day in enumerate(weather_data['forecast'][:3]):
                x_pos = table_start_x + (i * (col_width + col_spacing))
                column_center = x_pos + (col_width // 2)
                
                # Column background and border
                column_top = content_start_y + 30
                column_bottom = height - 10
                
                if self.color_mode != 'mono':
                    # Draw colored background
                    draw.rectangle([x_pos, column_top, x_pos + col_width, column_bottom], fill=panel_color)
                
                # Draw border
                draw.rectangle([x_pos, column_top, x_pos + col_width, column_bottom], 
                             outline=border_color, width=3 if use_colored_border else 2)
                
                # Day name
                day_text = day.get('date', 'Unknown')
                bbox = draw.textbbox((0, 0), day_text, font=day_font)
                day_width = bbox[2] - bbox[0]
                draw.text((column_center - (day_width // 2), column_top + 10), 
                         day_text, font=day_font, fill=self._get_color('black'))
                
                # Weather icon for the day
                icon_y = column_top + 45
                condition = day.get('condition', weather_data.get('condition', 'Clear'))
                icon_path = self._get_weather_icon(condition)
                if icon_path and os.path.exists(icon_path):
                    try:
                        png_data = cairosvg.svg2png(url=icon_path, output_width=60, output_height=60)
                        icon = Image.open(io.BytesIO(png_data)).convert('L')
                        img.paste(icon, (column_center - 30, icon_y))
                    except:
                        pass
                
                # High/Low temps
                temp_y = icon_y + 70
                high_text = f"H: {day.get('high_temp', 'N/A')}°"
                low_text = f"L: {day.get('low_temp', 'N/A')}°"
                
                # High temp (red if color)
                high_color = self._get_color('black')
                if self.color_mode == '6color':
                    high_color = (255, 0, 0)
                elif self.color_mode == '3color':
                    high_color = (255, 0, 0)
                    
                bbox = draw.textbbox((0, 0), high_text, font=temp_font)
                text_width = bbox[2] - bbox[0]
                draw.text((column_center - text_width//2, temp_y), high_text, font=temp_font, fill=high_color)
                
                # Low temp (blue if color)
                low_color = self._get_color('black')
                if self.color_mode == '6color':
                    low_color = (0, 0, 255)
                    
                bbox = draw.textbbox((0, 0), low_text, font=temp_font)
                text_width = bbox[2] - bbox[0]
                draw.text((column_center - text_width//2, temp_y + 25), low_text, font=temp_font, fill=low_color)
                
                # Sunrise/Sunset
                detail_y = temp_y + 55
                sunrise_text = f"↑ {day.get('sunrise', '6:30 AM')}"
                sunset_text = f"↓ {day.get('sunset', '7:30 PM')}"
                
                draw.text((x_pos + 10, detail_y), sunrise_text, font=small_font, fill=self._get_color('black'))
                draw.text((x_pos + 10, detail_y + 20), sunset_text, font=small_font, fill=self._get_color('black'))
                
        else:
            # Portrait mode - keep existing layout
            if no_header:
                icon_y = 50
                temp_y = 230
                condition_y = 270
                details_y = 330
            else:
                icon_y = 100
                temp_y = 280
                condition_y = 320
                details_y = 380
            
            # Weather icon (centered)
            icon_path = self._get_weather_icon(weather_data['condition'])
            if icon_path and os.path.exists(icon_path):
                try:
                    png_data = cairosvg.svg2png(url=icon_path, output_width=150, output_height=150)
                    icon = Image.open(io.BytesIO(png_data)).convert('L')
                    img.paste(icon, (width//2 - 75, icon_y))
                except:
                    pass
            
            # Temperature
            temp_text = f"{weather_data['temperature']}°F"
            font = self.fonts['header']
            bbox = draw.textbbox((0, 0), temp_text, font=font)
            text_width = bbox[2] - bbox[0]
            draw.text(((width - text_width) // 2, temp_y), temp_text, font=font, fill=self._get_color('black'))
            
            # Condition
            condition = weather_data['condition']
            font = self.fonts['title']
            bbox = draw.textbbox((0, 0), condition, font=font)
            text_width = bbox[2] - bbox[0]
            draw.text(((width - text_width) // 2, condition_y), condition, font=font, fill=self._get_color('black'))
            
            # Details
            details = [
                f"Feels like: {weather_data['feels_like']}°F",
                f"Humidity: {weather_data['humidity']}%",
                f"Location: {weather_data['location']}"
            ]
            
            y = details_y
            font = self.fonts['body']
            for detail in details:
                bbox = draw.textbbox((0, 0), detail, font=font)
                text_width = bbox[2] - bbox[0]
                draw.text(((width - text_width) // 2, y), detail, font=font, fill=self._get_color('black'))
                y += 30
        
        # Save image
        filename = f"weather_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join(self.cache_dir, filename)
        img.save(filepath)
        
        return filepath
    
    def _generate_stocks_image(self, stocks_data: list, size: Tuple[int, int], orientation: str = 'portrait', no_header: bool = False, header_info: dict = None) -> str:
        """Generate stocks display image - optimized for landscape"""
        width, height = size
        # Create image based on color mode
        if self.color_mode == 'mono':
            img = Image.new('L', (width, height), self._get_color('white'))
        else:
            img = Image.new('RGB', (width, height), self._get_color('white'))
        draw = ImageDraw.Draw(img)
        
        # Draw header
        if not no_header:
            self._draw_header(draw, width, orientation, header_info)
        
        if orientation == 'landscape':
            # Landscape layout - more horizontal space
            if no_header:
                header_height = 0
                start_y = 20
            else:
                header_height = 62
                start_y = header_height + 20
            
            # Calculate how many stocks can fit
            available_height = height - start_y - 20
            stock_height = 50  # Compact height for landscape
            stocks_to_show = min(len(stocks_data), available_height // stock_height, 6)
            
            # Column positions
            symbol_x = 30
            price_x = 200
            change_x = 350
            
            # Title row
            title_font = self._load_font(18)
            draw.text((symbol_x, start_y), "Symbol", font=title_font, fill=self._get_color('gray'))
            draw.text((price_x, start_y), "Price", font=title_font, fill=self._get_color('gray'))
            draw.text((change_x, start_y), "Change", font=title_font, fill=self._get_color('gray'))
            
            # Separator line
            y = start_y + 25
            draw.line([(20, y), (width - 20, y)], fill=self._get_color('gray'), width=1)
            y += 10
            
            # Stock items
            stock_font = self._load_font(16)
            for stock in stocks_data[:stocks_to_show]:
                # Symbol
                symbol_text = stock['symbol']
                draw.text((symbol_x, y), symbol_text, font=stock_font, fill=self._get_color('black'))
                
                # Price
                price_text = f"${stock['price']:.2f}"
                draw.text((price_x, y), price_text, font=stock_font, fill=self._get_color('black'))
                
                # Change with color
                change_text = f"{stock['change']:+.2f} ({stock['change_percent']:+.1f}%)"
                color = self._get_color('black') if stock['change'] >= 0 else self._get_color('gray')
                draw.text((change_x, y), change_text, font=stock_font, fill=color)
                
                y += stock_height
                
        else:
            # Portrait mode - keep existing layout
            if no_header:
                header_height = 0
                title_y = 20
                start_y = 70
            else:
                header_height = 50
                title_y = header_height + 20
                start_y = header_height + 70
            
            # Title
            title = "Stock Market"
            font = self.fonts['title']
            bbox = draw.textbbox((0, 0), title, font=font)
            text_width = bbox[2] - bbox[0]
            draw.text(((width - text_width) // 2, title_y), title, font=font, fill=self._get_color('black'))
            
            # Stock items
            y = start_y
            for stock in stocks_data[:5]:  # Show top 5 stocks
                # Stock symbol and name
                font = self.fonts['body']
                symbol_text = f"{stock['symbol']} - {stock['name'][:20]}"
                draw.text((20, y), symbol_text, font=font, fill=self._get_color('black'))
                
                # Price and change
                price_text = f"${stock['price']:.2f}"
                change_text = f"{stock['change']:+.2f} ({stock['change_percent']:+.2f}%)"
                
                # Price
                draw.text((20, y + 25), price_text, font=font, fill=self._get_color('black'))
                
                # Change (color based on positive/negative)
                color = self._get_color('black') if stock['change'] >= 0 else self._get_color('gray')
                draw.text((150, y + 25), change_text, font=font, fill=color)
                
                # Separator line
                draw.line([(20, y + 55), (width - 20, y + 55)], fill=self._get_color('gray'), width=1)
                
                y += 70
        
        # Save image
        filename = f"stocks_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join(self.cache_dir, filename)
        img.save(filepath)
        
        return filepath
    
    def _generate_news_image(self, news_data: list, size: Tuple[int, int], orientation: str = 'portrait', no_header: bool = False, header_info: dict = None) -> str:
        """Generate news display image - optimized for landscape"""
        width, height = size
        # Create image based on color mode
        if self.color_mode == 'mono':
            img = Image.new('L', (width, height), self._get_color('white'))
        else:
            img = Image.new('RGB', (width, height), self._get_color('white'))
        draw = ImageDraw.Draw(img)
        
        # Draw header
        if not no_header:
            self._draw_header(draw, width, orientation, header_info)
        
        if orientation == 'landscape':
            # Landscape layout - more compact
            if no_header:
                header_height = 0
                start_y = 20
            else:
                header_height = 62
                start_y = header_height + 15
            
            # Calculate available space
            available_height = height - start_y - 20
            article_height = 60  # Height per article in landscape
            articles_to_show = min(len(news_data), available_height // article_height, 5)
            
            # News items
            y = start_y
            headline_font = self._load_font(18)
            source_font = self._load_font(14)
            
            for i, article in enumerate(news_data[:articles_to_show]):
                # Headline - single line, truncated if needed
                headline = article['title']
                lines = self._wrap_text(headline, headline_font, width - 60)
                
                # Draw headline (max 2 lines in landscape)
                for j, line in enumerate(lines[:2]):
                    if j == 1 and len(lines) > 2:
                        # Truncate with ellipsis
                        line = line[:50] + "..."
                    draw.text((30, y + j * 22), line, font=headline_font, fill=self._get_color('black'))
                
                # Source/time if available
                if 'source' in article:
                    draw.text((30, y + 40), article['source'], font=source_font, fill=self._get_color('gray'))
                
                # Separator
                if i < articles_to_show - 1:
                    draw.line([(25, y + article_height - 5), (width - 25, y + article_height - 5)], 
                             fill=self._get_color('gray'), width=1)
                
                y += article_height
                
        else:
            # Portrait mode - keep existing layout
            if no_header:
                header_height = 0
                title_y = 20
                start_y = 70
            else:
                header_height = 50
                title_y = header_height + 20
                start_y = header_height + 70
            
            # Title
            title = "Latest News"
            font = self.fonts['title']
            bbox = draw.textbbox((0, 0), title, font=font)
            text_width = bbox[2] - bbox[0]
            draw.text(((width - text_width) // 2, title_y), title, font=font, fill=self._get_color('black'))
            
            # News items
            y = start_y
            font = self.fonts['body']
            
            for article in news_data[:4]:  # Show top 4 articles
                # Wrap headline
                lines = self._wrap_text(article['title'], font, width - 40)
                
                for line in lines[:2]:  # Max 2 lines per headline
                    draw.text((20, y), line, font=font, fill=self._get_color('black'))
                    y += 25
                
                # Add some spacing
                y += 15
                
                if y > height - 50:
                    break
        
        # Save image
        filename = f"news_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join(self.cache_dir, filename)
        img.save(filepath)
        
        return filepath
    
    def _generate_display_image(self, image_info: dict, size: Tuple[int, int], orientation: str = 'portrait', no_header: bool = False, header_info: dict = None) -> str:
        """Display a custom image"""
        width, height = size
        
        try:
            # Get image source
            if image_info.get('source') == 'display' and image_info.get('object_name'):
                # Fetch from MinIO
                from image_storage import ImageStorage
                image_storage = ImageStorage()
                image_data = image_storage.get_image_stream(image_info['object_name'])
                if image_data:
                    source_img = Image.open(io.BytesIO(image_data)).convert('L')
                else:
                    return self._generate_blank_image(size, orientation, no_header)
            elif image_info.get('path'):
                # Local file path
                source_img = Image.open(image_info['path']).convert('L')
            elif image_info.get('url'):
                # Remote URL (Unsplash, Pexels, etc.)
                import requests
                response = requests.get(image_info['url'], timeout=10)
                source_img = Image.open(io.BytesIO(response.content)).convert('L')
            else:
                return self._generate_blank_image(size, orientation, no_header)
            
            # Create display image based on color mode
            if self.color_mode == 'mono':
                img = Image.new('L', (width, height), self._get_color('white'))
            else:
                img = Image.new('RGB', (width, height), self._get_color('white'))
            draw = ImageDraw.Draw(img)
            
            # Draw header
            if not no_header:
                self._draw_header(draw, width, orientation, header_info)
            
            # Calculate image position (below header)
            header_height = 0 if no_header else (62 if orientation == 'landscape' else 50)
            content_height = height - header_height
            
            # Resize image to fit
            source_img.thumbnail((width - 20, content_height - 20), Image.Resampling.LANCZOS)
            
            # Center the image
            x = (width - source_img.width) // 2
            y = header_height + (content_height - source_img.height) // 2
            
            img.paste(source_img, (x, y))
            
            # Save image
            filename = f"display_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            filepath = os.path.join(self.cache_dir, filename)
            img.save(filepath)
            
            return filepath
        except Exception as e:
            print(f"Error displaying image: {e}")
            return self._generate_blank_image(size, orientation, no_header)
    
    def _generate_blank_image(self, size: Tuple[int, int], orientation: str = 'portrait', no_header: bool = False, header_info: dict = None) -> str:
        """Generate a blank image"""
        width, height = size
        
        # Create image based on color mode
        if self.color_mode == 'mono':
            img = Image.new('L', (width, height), self._get_color('white'))
        else:
            img = Image.new('RGB', (width, height), self._get_color('white'))
            
        draw = ImageDraw.Draw(img)
        
        # Draw header
        if not no_header:
            self._draw_header(draw, width, orientation, header_info)
        
        # Message
        # Adjust for header height
        header_height = 0 if no_header else (62 if orientation == 'landscape' else 50)
        
        message = "No content available"
        font = self.fonts['title']
        bbox = draw.textbbox((0, 0), message, font=font)
        text_width = bbox[2] - bbox[0]
        message_y = (height + header_height) // 2
        draw.text(((width - text_width) // 2, message_y), message, font=font, fill=self._get_color('gray'))
        
        # Save image
        filename = f"blank_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join(self.cache_dir, filename)
        img.save(filepath)
        
        return filepath
    
    def _draw_header(self, draw: ImageDraw, width: int, orientation: str = 'portrait', header_info: dict = None):
        """Draw header matching client format: date left, time center, weather right"""
        # Header height - 62 for landscape to match client
        header_height = 62 if orientation == 'landscape' else 50
        
        # Header background (black)
        draw.rectangle([(0, 0), (width, header_height)], fill=self._get_color('black'))
        
        font = self.fonts['body']
        padding = 10
        text_y = header_height // 2 - 10
        
        # Use client-provided header info if available
        print(f"DEBUG _draw_header: header_info type={type(header_info)}, value={header_info}")
        if header_info:
            print(f"DEBUG _draw_header: Using client header info: {header_info}")
            # Date on left - client provides formatted date
            date_text = header_info.get('date', '')
            if date_text:
                draw.text((padding, text_y), date_text, font=font, fill=self._get_color('white'))
            
            # Time in center - client provides formatted time
            time_text = header_info.get('time', '')
            if time_text:
                bbox = draw.textbbox((0, 0), time_text, font=font)
                time_width = bbox[2] - bbox[0]
                draw.text((width // 2 - time_width // 2, text_y), time_text, font=font, fill=self._get_color('white'))
            
            # Weather on right - client provides weather string
            weather_text = header_info.get('weather', '')
            if weather_text:
                bbox = draw.textbbox((0, 0), weather_text, font=font)
                weather_width = bbox[2] - bbox[0]
                draw.text((width - weather_width - padding, text_y), weather_text, font=font, fill=self._get_color('white'))
        else:
            print(f"DEBUG _draw_header: No client header info, using UTC. header_info={header_info}")
            # Fallback to UTC time if no client header info
            now = datetime.utcnow()
            
            # Format to match client: "18 Jul 25" for date, "05:15" for time
            date_text = now.strftime("%d %b %y")
            time_text = now.strftime("%H:%M")
            
            # Date on left
            draw.text((padding, text_y), date_text, font=font, fill=self._get_color('white'))
            
            # Time in center
            bbox = draw.textbbox((0, 0), time_text, font=font)
            time_width = bbox[2] - bbox[0]
            draw.text((width // 2 - time_width // 2, text_y), time_text, font=font, fill=self._get_color('white'))
            
            # Note: Weather not available without client data
    
    def _wrap_text(self, text: str, font: ImageFont, max_width: int) -> list:
        """Wrap text to fit within max_width"""
        words = text.split()
        lines = []
        current_line = []
        
        for word in words:
            test_line = ' '.join(current_line + [word])
            bbox = font.getbbox(test_line)
            if bbox[2] <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                    current_line = [word]
                else:
                    lines.append(word)
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return lines
    
    def _get_weather_icon(self, condition: str) -> Optional[str]:
        """Get weather icon path based on condition"""
        # Map conditions to icon files
        condition_lower = condition.lower()
        
        icon_map = {
            'clear': 'clear-day.svg',
            'sunny': 'clear-day.svg',
            'cloudy': 'cloudy.svg',
            'partly cloudy': 'cloudy-3-day.svg',
            'rain': 'rainy-3.svg',
            'snow': 'snowy-3.svg',
            'fog': 'fog.svg',
            'wind': 'wind.svg',
            'storm': 'thunderstorms.svg'
        }
        
        # Find matching icon
        for key, icon in icon_map.items():
            if key in condition_lower:
                icon_path = os.path.join(self.assets_dir, 'icons', icon)
                if os.path.exists(icon_path):
                    return icon_path
        
        return None