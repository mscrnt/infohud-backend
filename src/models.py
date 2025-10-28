"""
SQLite models for persistent storage
"""
import sqlite3
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
import os

class DisplayDatabase:
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'displays.db')
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize database tables"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS displays (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    resolution TEXT DEFAULT '400x600',
                    orientation TEXT DEFAULT 'portrait',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS display_configs (
                    display_id TEXT PRIMARY KEY,
                    config_json TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (display_id) REFERENCES displays(id) ON DELETE CASCADE
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS display_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    display_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_data TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (display_id) REFERENCES displays(id) ON DELETE CASCADE
                )
            ''')
            
            # Create indexes
            conn.execute('CREATE INDEX IF NOT EXISTS idx_logs_display_id ON display_logs(display_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_logs_created_at ON display_logs(created_at)')
    
    def save_display(self, display_id: str, name: str, resolution: str = '400x600', 
                    orientation: str = 'portrait') -> bool:
        """Save or update display information"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO displays (id, name, resolution, orientation)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        resolution = excluded.resolution,
                        orientation = excluded.orientation,
                        updated_at = CURRENT_TIMESTAMP
                ''', (display_id, name, resolution, orientation))
                return True
        except Exception as e:
            print(f"Error saving display: {e}")
            return False
    
    def save_config(self, display_id: str, config: Dict[str, Any]) -> bool:
        """Save display configuration"""
        try:
            config_json = json.dumps(config)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO display_configs (display_id, config_json)
                    VALUES (?, ?)
                    ON CONFLICT(display_id) DO UPDATE SET
                        config_json = excluded.config_json,
                        updated_at = CURRENT_TIMESTAMP
                ''', (display_id, config_json))
                return True
        except Exception as e:
            print(f"Error saving config: {e}")
            return False
    
    def get_config(self, display_id: str) -> Optional[Dict[str, Any]]:
        """Get display configuration"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    'SELECT config_json FROM display_configs WHERE display_id = ?',
                    (display_id,)
                )
                row = cursor.fetchone()
                if row:
                    return json.loads(row[0])
                return None
        except Exception as e:
            print(f"Error getting config: {e}")
            return None
    
    def get_all_displays(self) -> List[Dict[str, Any]]:
        """Get all displays with their configs"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute('''
                    SELECT d.*, c.config_json
                    FROM displays d
                    LEFT JOIN display_configs c ON d.id = c.display_id
                    ORDER BY d.updated_at DESC
                ''')
                
                displays = []
                for row in cursor:
                    display = dict(row)
                    if display['config_json']:
                        display['config'] = json.loads(display['config_json'])
                        del display['config_json']
                    displays.append(display)
                
                return displays
        except Exception as e:
            print(f"Error getting all displays: {e}")
            return []
    
    def log_event(self, display_id: str, event_type: str, event_data: Dict[str, Any] = None):
        """Log display events for analytics"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO display_logs (display_id, event_type, event_data)
                    VALUES (?, ?, ?)
                ''', (display_id, event_type, json.dumps(event_data) if event_data else None))
        except Exception as e:
            print(f"Error logging event: {e}")
    
    def get_display_stats(self, display_id: str, days: int = 7) -> Dict[str, Any]:
        """Get display statistics"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Get event counts
                cursor = conn.execute('''
                    SELECT event_type, COUNT(*) as count
                    FROM display_logs
                    WHERE display_id = ?
                    AND created_at > datetime('now', '-' || ? || ' days')
                    GROUP BY event_type
                ''', (display_id, days))
                
                stats = {
                    'event_counts': {row[0]: row[1] for row in cursor},
                    'days': days
                }
                
                return stats
        except Exception as e:
            print(f"Error getting stats: {e}")
            return {}