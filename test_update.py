#!/usr/bin/env python3
"""
Test Update System
Create and deploy test updates
"""

import requests
import json
import time
from datetime import datetime

# Backend URL
BACKEND_URL = "http://localhost:5110"

def test_create_update():
    """Test creating an update package"""
    print("\n=== Testing Update Creation ===")
    
    # Create update
    version = f"2.0.{int(time.time()) % 100}"  # Simple versioning for test
    data = {
        "version": version,
        "source_dir": "/mnt/d/Projects/infohud",
        "changelog": f"Test update created at {datetime.now()}"
    }
    
    print(f"Creating update package for version {version}...")
    response = requests.post(f"{BACKEND_URL}/api/updates/create", json=data)
    
    if response.status_code == 200:
        result = response.json()
        print(f"✓ Update package created successfully!")
        print(f"  Version: {result['version']}")
        print(f"  Checksum: {result['checksum']}")
        print(f"  Size: {result['size']} bytes")
        print(f"  Download URL: {result['download_url']}")
        return result['version']
    else:
        print(f"✗ Failed to create update: {response.text}")
        return None

def test_list_updates():
    """Test listing available updates"""
    print("\n=== Testing Update Listing ===")
    
    response = requests.get(f"{BACKEND_URL}/api/updates/list")
    
    if response.status_code == 200:
        result = response.json()
        versions = result.get('versions', [])
        
        if versions:
            print(f"✓ Found {len(versions)} update(s):")
            for v in versions[:5]:  # Show last 5
                print(f"  - Version {v['version']} ({v['created']})")
                print(f"    Size: {v['size']} bytes")
                if v.get('changelog'):
                    print(f"    Changelog: {v['changelog']}")
        else:
            print("No updates available")
    else:
        print(f"✗ Failed to list updates: {response.text}")

def test_get_latest():
    """Test getting latest update info"""
    print("\n=== Testing Latest Update Info ===")
    
    response = requests.get(f"{BACKEND_URL}/api/updates/latest")
    
    if response.status_code == 200:
        result = response.json()
        
        if result.get('available'):
            print(f"✓ Latest update available:")
            print(f"  Version: {result['version']}")
            print(f"  Created: {result['created']}")
            print(f"  Download: {result['download_url']}")
        else:
            print("No updates available")
    else:
        print(f"✗ Failed to get latest: {response.text}")

def test_deploy_update(version=None):
    """Test deploying an update"""
    print("\n=== Testing Update Deployment ===")
    
    data = {"version": version or "latest"}
    
    print(f"Deploying update (version: {data['version']})...")
    response = requests.post(f"{BACKEND_URL}/api/updates/deploy", json=data)
    
    if response.status_code == 200:
        result = response.json()
        print(f"✓ Update deployed successfully!")
        print(f"  Version: {result['version']}")
        print(f"  Status: {result['status']}")
        print(f"  Notified: {result['notified_clients']}")
    else:
        print(f"✗ Failed to deploy update: {response.text}")

def test_mqtt_status():
    """Check MQTT status"""
    print("\n=== Checking MQTT Status ===")
    
    response = requests.get(f"{BACKEND_URL}/api/mqtt/status")
    
    if response.status_code == 200:
        result = response.json()
        print(f"MQTT Connected: {result.get('connected')}")
        print(f"Broker: {result.get('broker')}")
    else:
        print(f"✗ Failed to get MQTT status: {response.text}")

def run_all_tests():
    """Run all update tests"""
    print("InfoHUD Update System Test")
    print("=" * 40)
    
    # Check MQTT first
    test_mqtt_status()
    
    # Test update operations
    test_list_updates()
    test_get_latest()
    
    # Create a new update
    version = test_create_update()
    
    if version:
        # Wait a bit
        print("\nWaiting 2 seconds...")
        time.sleep(2)
        
        # Deploy it
        deploy = input("\nDeploy this update to all clients? (y/N): ")
        if deploy.lower() == 'y':
            test_deploy_update(version)
        else:
            print("Skipping deployment")
    
    print("\n=== Test Complete ===")

if __name__ == "__main__":
    run_all_tests()