#!/usr/bin/env python3
"""
Dependency Installation Script for Sendlume Backend
This script helps install and verify sentence-transformers and related dependencies.
"""

import subprocess
import sys
import importlib

def run_command(command, description):
    """Run a shell command and return success status"""
    print(f"🔄 {description}...")
    try:
        result = subprocess.run(command, shell=True, check=True, capture_output=True, text=True)
        print(f"✅ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed: {e}")
        if e.stdout:
            print(f"   Output: {e.stdout}")
        if e.stderr:
            print(f"   Error: {e.stderr}")
        return False

def check_package(package_name):
    """Check if a package is installed and importable"""
    try:
        importlib.import_module(package_name)
        print(f"✅ {package_name} is installed and importable")
        return True
    except ImportError:
        print(f"❌ {package_name} is not installed or not importable")
        return False

def main():
    print("🚀 Sendlume Backend Dependency Installation")
    print("=" * 50)
    
    # Check Python version
    print(f"🐍 Python version: {sys.version}")
    
    # Upgrade pip first
    run_command("python -m pip install --upgrade pip", "Upgrading pip")
    
    # Install core dependencies
    print("\n📦 Installing core dependencies...")
    run_command("pip install -r requirements.txt", "Installing from requirements.txt")
    
    # Try to install sentence-transformers specifically
    print("\n🧠 Installing sentence-transformers...")
    if run_command("pip install sentence-transformers>=2.2.0", "Installing sentence-transformers"):
        print("✅ sentence-transformers installed successfully")
    else:
        print("⚠️ sentence-transformers installation failed, trying alternative...")
        run_command("pip install sentence-transformers", "Installing sentence-transformers (no version constraint)")
    
    # Install PyTorch if needed (for sentence-transformers)
    print("\n🔥 Installing PyTorch (required for sentence-transformers)...")
    if not check_package("torch"):
        run_command("pip install torch", "Installing PyTorch")
    
    # Install transformers if needed
    print("\n🔄 Installing transformers...")
    if not check_package("transformers"):
        run_command("pip install transformers", "Installing transformers")
    
    # Final verification
    print("\n🔍 Verifying installations...")
    packages_to_check = [
        "flask", "requests", "composio", "openai", 
        "google.generativeai", "sentence_transformers", 
        "PyPDF2", "dotenv", "numpy", "torch", "transformers"
    ]
    
    all_good = True
    for package in packages_to_check:
        if not check_package(package):
            all_good = False
    
    print("\n" + "=" * 50)
    if all_good:
        print("🎉 All dependencies installed successfully!")
        print("🚀 You can now run your Sendlume backend!")
    else:
        print("⚠️ Some dependencies may have issues.")
        print("💡 Try running: pip install --upgrade --force-reinstall sentence-transformers")
        print("💡 Or check: https://www.sbert.net/docs/installation.html")
    
    print("\n💡 If you still have issues:")
    print("   1. Try: pip install --upgrade --force-reinstall sentence-transformers")
    print("   2. Check your Python version (3.8+ recommended)")
    print("   3. Ensure you have enough disk space")
    print("   4. Try creating a fresh virtual environment")

if __name__ == "__main__":
    main()

