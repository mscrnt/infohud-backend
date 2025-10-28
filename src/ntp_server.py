"""
Simple NTP Server for InfoHUD
Provides time synchronization for display clients
"""

import socket
import struct
import time
import threading
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class SimpleNTPServer:
    """
    Simplified NTP server that provides current time to clients
    Note: This is a basic implementation suitable for local network use
    """
    
    def __init__(self, port=123):
        self.port = port
        self.socket = None
        self.running = False
        self.thread = None
        
        # NTP timestamp epoch (1900-01-01 00:00:00)
        self.NTP_EPOCH = datetime(1900, 1, 1)
        self.UNIX_EPOCH = datetime(1970, 1, 1)
        self.NTP_DELTA = (self.UNIX_EPOCH - self.NTP_EPOCH).total_seconds()
        
    def start(self):
        """Start the NTP server"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind(('0.0.0.0', self.port))
            self.socket.settimeout(1.0)
            
            self.running = True
            self.thread = threading.Thread(target=self._serve, daemon=True)
            self.thread.start()
            
            logger.info(f"NTP server started on port {self.port}")
            return True
            
        except PermissionError:
            logger.error("Permission denied. NTP uses port 123 which requires root privileges.")
            logger.info("Consider using a high port (>1024) or running with sudo")
            return False
        except Exception as e:
            logger.error(f"Failed to start NTP server: {e}")
            return False
    
    def stop(self):
        """Stop the NTP server"""
        self.running = False
        if self.socket:
            self.socket.close()
        if self.thread:
            self.thread.join(timeout=2)
        logger.info("NTP server stopped")
    
    def _serve(self):
        """Main server loop"""
        while self.running:
            try:
                # Receive request
                data, addr = self.socket.recvfrom(1024)
                if len(data) >= 48:  # Minimum NTP packet size
                    # Process request
                    response = self._create_ntp_response(data)
                    # Send response
                    self.socket.sendto(response, addr)
                    logger.debug(f"NTP response sent to {addr[0]}:{addr[1]}")
                    
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"NTP server error: {e}")
    
    def _create_ntp_response(self, request):
        """Create NTP response packet"""
        # Parse request (we only need the transmit timestamp)
        # NTP packet format is 48 bytes
        
        # Get current time
        current_time = time.time()
        ntp_time = current_time + self.NTP_DELTA
        
        # Convert to NTP timestamp format (seconds and fraction)
        seconds = int(ntp_time)
        fraction = int((ntp_time - seconds) * (2**32))
        
        # Build response packet
        # Byte 0: LI (2 bits), Version (3 bits), Mode (3 bits)
        # LI = 0 (no warning), Version = 3, Mode = 4 (server)
        byte0 = 0b00011100  # LI=00, Version=011, Mode=100
        
        # Byte 1: Stratum (we claim stratum 2 - secondary reference)
        stratum = 2
        
        # Bytes 2-3: Poll and Precision
        poll = 0
        precision = 0xFA  # -6 (2^-6 = 0.015625 seconds)
        
        # Bytes 4-7: Root Delay (0)
        root_delay = 0
        
        # Bytes 8-11: Root Dispersion (0)
        root_dispersion = 0
        
        # Bytes 12-15: Reference ID (we use "LOCL" for local clock)
        ref_id = b'LOCL'
        
        # Bytes 16-23: Reference Timestamp (last sync time)
        ref_timestamp = struct.pack('!II', seconds, fraction)
        
        # Bytes 24-31: Origin Timestamp (from request)
        origin_timestamp = request[40:48] if len(request) >= 48 else b'\x00' * 8
        
        # Bytes 32-39: Receive Timestamp (when we received request)
        recv_timestamp = struct.pack('!II', seconds, fraction)
        
        # Bytes 40-47: Transmit Timestamp (when we send response)
        trans_timestamp = struct.pack('!II', seconds, fraction)
        
        # Build packet
        packet = struct.pack('!BBbb', byte0, stratum, poll, precision)
        packet += struct.pack('!I', root_delay)
        packet += struct.pack('!I', root_dispersion)
        packet += ref_id
        packet += ref_timestamp
        packet += origin_timestamp
        packet += recv_timestamp
        packet += trans_timestamp
        
        return packet
    
    def get_current_time(self):
        """Get current server time for display"""
        return {
            'unix': time.time(),
            'iso': datetime.utcnow().isoformat() + 'Z',
            'ntp': time.time() + self.NTP_DELTA
        }

class NTPClient:
    """Simple NTP client for testing"""
    
    @staticmethod
    def get_time(server='localhost', port=123, timeout=5):
        """Get time from NTP server"""
        try:
            # Create request packet (48 bytes, mostly zeros)
            # Byte 0: LI=00, Version=011, Mode=011 (client)
            request = bytearray(48)
            request[0] = 0b00011011
            
            # Send request
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(timeout)
            sock.sendto(request, (server, port))
            
            # Receive response
            response, addr = sock.recvfrom(1024)
            sock.close()
            
            if len(response) >= 48:
                # Extract transmit timestamp (bytes 40-47)
                seconds, fraction = struct.unpack('!II', response[40:48])
                
                # Convert from NTP to Unix timestamp
                ntp_epoch = datetime(1900, 1, 1)
                unix_epoch = datetime(1970, 1, 1)
                ntp_delta = (unix_epoch - ntp_epoch).total_seconds()
                
                unix_time = seconds - ntp_delta
                return {
                    'server': server,
                    'unix_time': unix_time,
                    'datetime': datetime.fromtimestamp(unix_time),
                    'iso': datetime.fromtimestamp(unix_time).isoformat()
                }
            
        except Exception as e:
            raise Exception(f"NTP request failed: {e}")

# Integration with Flask app
def setup_ntp_server(app, port=1123):  # Use high port to avoid permission issues
    """Setup NTP server as part of Flask app"""
    ntp_server = SimpleNTPServer(port=port)
    
    @app.route('/api/time', methods=['GET'])
    def get_server_time():
        """Get current server time"""
        return {
            'server_time': ntp_server.get_current_time(),
            'ntp_port': port,
            'ntp_enabled': ntp_server.running
        }
    
    @app.route('/api/time/sync', methods=['GET'])
    def sync_time():
        """Endpoint for simple HTTP time sync"""
        return {
            'unix': time.time(),
            'iso': datetime.utcnow().isoformat() + 'Z',
            'timezone': 'UTC'
        }
    
    # Start NTP server
    if ntp_server.start():
        app.ntp_server = ntp_server
        logger.info(f"NTP server available on port {port}")
    else:
        logger.warning("NTP server could not be started (try a port > 1024)")
    
    return ntp_server