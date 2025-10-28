"""
Update Manager for InfoHUD
Handles client code updates and versioning
"""

import os
import json
import hashlib
import shutil
import subprocess
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple
import tarfile
import tempfile

logger = logging.getLogger(__name__)

class UpdateManager:
    def __init__(self, updates_dir: str = "updates"):
        self.updates_dir = Path(updates_dir)
        self.updates_dir.mkdir(exist_ok=True)
        self.versions_file = self.updates_dir / "versions.json"
        self.versions = self._load_versions()
        
    def _load_versions(self) -> Dict:
        """Load version history"""
        if self.versions_file.exists():
            with open(self.versions_file, 'r') as f:
                return json.load(f)
        return {
            "current": "2.0.0",
            "releases": {}
        }
    
    def _save_versions(self):
        """Save version history"""
        with open(self.versions_file, 'w') as f:
            json.dump(self.versions, f, indent=2)
    
    def create_update_package(self, source_dir: str, version: str, changelog: str = "") -> Tuple[str, str]:
        """
        Create an update package from source directory
        Returns: (package_path, checksum)
        """
        logger.info(f"Creating update package for version {version}")
        
        # Validate version format
        if not self._validate_version(version):
            raise ValueError(f"Invalid version format: {version}")
        
        # Create package directory
        package_dir = self.updates_dir / version
        package_dir.mkdir(exist_ok=True)
        
        # Package filename
        package_file = package_dir / f"infohud-client-{version}.tar.gz"
        
        # Create manifest
        manifest = {
            "version": version,
            "created": datetime.now().isoformat(),
            "changelog": changelog,
            "files": []
        }
        
        # Files to include in update
        include_patterns = [
            "src/*.py",
            "lib/**/*.py",
            "assets/**/*",
            "systemd/*.service",
            "requirements.txt",
            "README.md"
        ]
        
        # Create temporary directory for staging
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            
            # Copy files
            source_path = Path(source_dir)
            for pattern in include_patterns:
                for file in source_path.glob(pattern):
                    if file.is_file():
                        relative_path = file.relative_to(source_path)
                        dest_path = temp_path / relative_path
                        dest_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(file, dest_path)
                        
                        # Add to manifest
                        file_hash = self._calculate_hash(file)
                        manifest["files"].append({
                            "path": str(relative_path),
                            "hash": file_hash,
                            "size": file.stat().st_size
                        })
            
            # Write manifest
            manifest_path = temp_path / "manifest.json"
            with open(manifest_path, 'w') as f:
                json.dump(manifest, f, indent=2)
            
            # Create update script
            update_script = temp_path / "update.sh"
            update_script.write_text(self._generate_update_script(version))
            update_script.chmod(0o755)
            
            # Create tarball
            with tarfile.open(package_file, "w:gz") as tar:
                for item in temp_path.iterdir():
                    tar.add(item, arcname=item.name)
        
        # Calculate package checksum
        checksum = self._calculate_hash(package_file)
        
        # Update version history
        self.versions["current"] = version
        self.versions["releases"][version] = {
            "file": str(package_file),
            "checksum": checksum,
            "created": datetime.now().isoformat(),
            "changelog": changelog,
            "size": package_file.stat().st_size
        }
        self._save_versions()
        
        logger.info(f"Update package created: {package_file} (checksum: {checksum})")
        return str(package_file), checksum
    
    def _validate_version(self, version: str) -> bool:
        """Validate semantic version format"""
        parts = version.split('.')
        if len(parts) != 3:
            return False
        
        try:
            for part in parts:
                int(part)
            return True
        except ValueError:
            return False
    
    def _calculate_hash(self, file_path: Path) -> str:
        """Calculate SHA256 hash of file"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    
    def _generate_update_script(self, version: str) -> str:
        """Generate update script for clients"""
        return f"""#!/bin/bash
# InfoHUD Client Update Script
# Version: {version}

set -e

echo "Starting InfoHUD client update to version {version}"

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "Please run as root"
    exit 1
fi

# Stop service
echo "Stopping InfoHUD service..."
systemctl stop infohud-client || true

# Backup current installation
echo "Creating backup..."
BACKUP_DIR="/opt/infohud.backup.$(date +%Y%m%d_%H%M%S)"
if [ -d "/opt/infohud" ]; then
    cp -r /opt/infohud "$BACKUP_DIR"
fi

# Extract update files
echo "Extracting update files..."
TEMP_DIR=$(mktemp -d)
tar -xf "$0" -C "$TEMP_DIR" --skip-old-files

# Verify manifest
if [ ! -f "$TEMP_DIR/manifest.json" ]; then
    echo "Error: Invalid update package (missing manifest)"
    exit 1
fi

# Apply update
echo "Applying update..."
mkdir -p /opt/infohud

# Copy files preserving structure
for dir in src lib assets systemd; do
    if [ -d "$TEMP_DIR/$dir" ]; then
        cp -r "$TEMP_DIR/$dir" /opt/infohud/
    fi
done

# Copy other files
for file in requirements.txt README.md; do
    if [ -f "$TEMP_DIR/$file" ]; then
        cp "$TEMP_DIR/$file" /opt/infohud/
    fi
done

# Update Python dependencies if requirements changed
if [ -f "$TEMP_DIR/requirements.txt" ]; then
    echo "Updating Python dependencies..."
    pip3 install -r /opt/infohud/requirements.txt
fi

# Update systemd service if changed
if [ -f "$TEMP_DIR/systemd/infohud-client.service" ]; then
    echo "Updating systemd service..."
    cp "$TEMP_DIR/systemd/infohud-client.service" /etc/systemd/system/
    systemctl daemon-reload
fi

# Clean up
rm -rf "$TEMP_DIR"

# Restart service
echo "Starting InfoHUD service..."
systemctl start infohud-client

# Verify service is running
sleep 5
if systemctl is-active --quiet infohud-client; then
    echo "Update completed successfully!"
    echo "InfoHUD client is now running version {version}"
    
    # Remove backup if successful
    rm -rf "$BACKUP_DIR"
else
    echo "Error: Service failed to start after update"
    echo "Backup preserved at: $BACKUP_DIR"
    echo "To restore: rm -rf /opt/infohud && mv $BACKUP_DIR /opt/infohud"
    exit 1
fi

exit 0
"""
    
    def get_latest_version(self) -> Dict:
        """Get information about the latest version"""
        if not self.versions["releases"]:
            return {
                "version": self.versions["current"],
                "available": False
            }
        
        latest = self.versions["current"]
        release = self.versions["releases"].get(latest, {})
        
        return {
            "version": latest,
            "checksum": release.get("checksum", ""),
            "size": release.get("size", 0),
            "created": release.get("created", ""),
            "changelog": release.get("changelog", ""),
            "download_url": f"/api/updates/download/{latest}",
            "available": bool(release)
        }
    
    def get_version_info(self, version: str) -> Optional[Dict]:
        """Get information about a specific version"""
        return self.versions["releases"].get(version)
    
    def get_update_package_path(self, version: str) -> Optional[str]:
        """Get the file path for a specific version"""
        release = self.versions["releases"].get(version)
        if release and os.path.exists(release["file"]):
            return release["file"]
        return None
    
    def list_versions(self) -> list:
        """List all available versions"""
        versions = []
        for version, info in self.versions["releases"].items():
            versions.append({
                "version": version,
                "created": info["created"],
                "size": info["size"],
                "changelog": info["changelog"]
            })
        
        # Sort by version (newest first)
        versions.sort(key=lambda x: x["version"], reverse=True)
        return versions
    
    def cleanup_old_versions(self, keep_count: int = 5):
        """Remove old version packages, keeping the most recent ones"""
        versions = list(self.versions["releases"].keys())
        versions.sort(reverse=True)
        
        if len(versions) <= keep_count:
            return
        
        for version in versions[keep_count:]:
            release = self.versions["releases"][version]
            package_file = Path(release["file"])
            
            if package_file.exists():
                package_file.unlink()
                logger.info(f"Removed old version package: {version}")
            
            # Remove from history
            del self.versions["releases"][version]
        
        self._save_versions()
    
    def create_rollback_package(self) -> Tuple[str, str]:
        """Create a rollback package from current /opt/infohud installation"""
        if not Path("/opt/infohud").exists():
            raise ValueError("No installation found at /opt/infohud")
        
        # Get current version from client
        version_file = Path("/opt/infohud/VERSION")
        if version_file.exists():
            current_version = version_file.read_text().strip()
        else:
            current_version = "unknown"
        
        rollback_version = f"{current_version}-rollback-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        return self.create_update_package("/opt/infohud", rollback_version, 
                                        "Rollback package created from current installation")