#!/usr/bin/env python3
"""
Instagram Reels Transcription Pipeline - OPTIMIZED
===================================================
Automated pipeline to scrape Instagram Reels and generate AI transcripts.

Step 1: Scrape Reel URLs + metadata from Instagram profile (apify/instagram-reel-scraper)
Step 2: Get AI transcripts via GetTranscribe.ai API (speech-to-text)
        - Uses concurrent processing (ThreadPoolExecutor) for 5x faster transcription
        - Processes multiple reels simultaneously instead of one-at-a-time
        - Resumes from where it stopped if interrupted

Output: Clean JSON with reel_url, title, post_date, transcript, caption

Requirements:
    pip install -r requirements.txt

Performance:
    - Sequential (old approach): ~500s for 250 reels (2s delay each)
    - Concurrent (this version): ~100-150s for 250 reels (5 workers)

License: MIT
Repository: https://github.com/yourusername/instagram-reels-transcriber
"""

import json
import time
import os
from datetime import datetime
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
import requests
from apify_client import ApifyClient

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # dotenv not installed, will use system environment variables
    pass

# ============================================================================
# CONFIGURATION
# ============================================================================

# Load environment variables (create a .env file with your API keys)
# See .env.example for template
APIFY_TOKEN = os.getenv("APIFY_TOKEN")
GETTRANSCRIBE_API_KEY = os.getenv("GETTRANSCRIBE_API_KEY")

# Instagram profile to scrape
INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "")

# How many Reels to process (increase to get all Reels in date range)
REELS_LIMIT = int(os.getenv("REELS_LIMIT", "250"))

# Date filtering (format: YYYY-MM-DD)
# Leave None to process all available reels
START_DATE = os.getenv("START_DATE", None)  # e.g., "2024-01-01"
END_DATE = os.getenv("END_DATE", None)      # e.g., "2024-12-31" or None for current date

# Concurrent processing (how many reels to transcribe simultaneously)
# Higher = faster but may hit API rate limits. Recommended: 3-10
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "5"))

# Output file
JSON_OUTPUT = os.getenv("JSON_OUTPUT", "instagram_reels_transcribed.json")


# ============================================================================
# STEP 1: GET REEL URLs FROM PROFILE
# ============================================================================

def get_reel_urls(username: str, limit: int = 3) -> List[Dict]:
    """
    Step 1: Scrape Reel URLs and metadata from Instagram profile.

    Args:
        username: Instagram username
        limit: Number of Reels to scrape

    Returns:
        List of dictionaries with url and title
    """
    print(f"\n{'='*70}")
    print(f"STEP 1: Scraping {limit} Reel URLs from @{username}")
    print(f"{'='*70}\n")

    try:
        client = ApifyClient(APIFY_TOKEN)

        # Configure the Instagram Reel Scraper
        run_input = {
            "username": [username],
            "resultsLimit": limit,
        }

        print(f"Starting Apify actor: apify/instagram-reel-scraper")
        print(f"Target: @{username}")
        print(f"Limit: {limit} Reels")
        print(f"\nWaiting for scraper to complete...\n")

        # Run the actor
        run = client.actor("apify/instagram-reel-scraper").call(
            run_input=run_input,
            timeout_secs=300  # 5 minute timeout
        )

        # Check status
        run_status = run.get("status")
        print(f"Scraper status: {run_status}")

        if run_status != "SUCCEEDED":
            print(f"⚠ Warning: Status is {run_status}, attempting to retrieve results anyway...")

        # Extract Reel URLs and metadata from results
        print(f"\nExtracting Reel URLs from dataset...")

        reels_data = []
        dataset_client = client.dataset(run["defaultDatasetId"])

        for item in dataset_client.iterate_items():
            # Try multiple possible URL fields
            url = (item.get("url") or
                   item.get("shortcodeUrl") or
                   item.get("displayUrl") or
                   f"https://www.instagram.com/reel/{item.get('shortcode', '')}/")

            # Extract post date/timestamp
            post_date = item.get("timestamp") or item.get("ownerTimestamp") or item.get("takenAtTimestamp")

            # Filter by date if START_DATE or END_DATE is set
            if START_DATE or END_DATE:
                if post_date:
                    try:
                        # Convert timestamp to datetime
                        if isinstance(post_date, (int, float)):
                            # Unix timestamp
                            post_datetime = datetime.fromtimestamp(post_date)
                        else:
                            # ISO string
                            post_datetime = datetime.fromisoformat(str(post_date).replace("Z", "+00:00"))

                        # Check against date range
                        if START_DATE:
                            start = datetime.fromisoformat(START_DATE)
                            if post_datetime < start:
                                continue  # Skip this reel, too old

                        if END_DATE:
                            end = datetime.fromisoformat(END_DATE)
                            if post_datetime > end:
                                continue  # Skip this reel, too new
                    except:
                        pass  # If date parsing fails, include the reel

            # Extract title/caption (use first line or truncate)
            caption = item.get("caption", "")
            if caption:
                # Use first line as title
                title = caption.split('\n')[0][:100]  # First line, max 100 chars
            else:
                title = f"Instagram Reel - {item.get('shortcode', 'Unknown')}"

            reel_info = {
                "url": url,
                "title": title,
                "full_caption": caption,
                "post_date": post_date
            }

            if url and url not in [r["url"] for r in reels_data]:
                reels_data.append(reel_info)

                # Format date for display
                date_str = "Unknown date"
                if post_date:
                    try:
                        if isinstance(post_date, (int, float)):
                            date_str = datetime.fromtimestamp(post_date).strftime("%b %d, %Y")
                        else:
                            date_str = datetime.fromisoformat(str(post_date).replace("Z", "+00:00")).strftime("%b %d, %Y")
                    except:
                        pass

                print(f"  ✓ Found: {url}")
                print(f"    Title: {title}")
                print(f"    Date: {date_str}")

        # Limit to requested number
        reels_data = reels_data[:limit]

        print(f"\n✓ Successfully found {len(reels_data)} Reels with metadata\n")
        return reels_data

    except Exception as e:
        print(f"\n✗ ERROR in Step 1: {e}\n")
        return []


# ============================================================================
# HELPER: LOAD ALREADY PROCESSED REELS
# ============================================================================

def load_processed_reels(json_path: str) -> set:
    """
    Load already processed reel URLs from existing JSON file.

    Args:
        json_path: Path to the JSON file

    Returns:
        Set of already processed reel URLs
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            processed_urls = {reel["reel_url"] for reel in data}
            print(f"✓ Found {len(processed_urls)} already processed reels")
            return processed_urls
    except FileNotFoundError:
        print("✓ No existing file found, starting fresh")
        return set()
    except Exception as e:
        print(f"⚠ Error loading existing file: {e}")
        return set()


# ============================================================================
# STEP 2: TRANSCRIBE REELS VIA GETTRANSCRIBE.AI (CONCURRENT)
# ============================================================================

def transcribe_single_reel(reel_info: Dict, idx: int, total: int) -> Dict:
    """
    Transcribe a single reel (helper function for concurrent processing).

    Args:
        reel_info: Dictionary with url, title, full_caption, post_date
        idx: Current index (for logging)
        total: Total number of reels (for logging)

    Returns:
        Dictionary with transcription result or None if failed
    """
    reel_url = reel_info["url"]
    title = reel_info["title"]
    full_caption = reel_info["full_caption"]
    post_date = reel_info.get("post_date")

    print(f"[{idx}/{total}] Transcribing: {reel_url}")
    print(f"    Title: {title}")

    try:
        # Call GetTranscribe.ai API (correct endpoint)
        response = requests.post(
            "https://api.gettranscribe.ai/transcriptions",
            headers={
                "x-api-key": GETTRANSCRIBE_API_KEY,
                "Content-Type": "application/json"
            },
            json={
                "url": reel_url
            },
            timeout=120
        )

        if response.status_code in [200, 201]:  # 201 = Created (success)
            data = response.json()

            # Format post date for JSON
            formatted_post_date = ""
            if post_date:
                try:
                    if isinstance(post_date, (int, float)):
                        formatted_post_date = datetime.fromtimestamp(post_date).isoformat()
                    else:
                        formatted_post_date = str(post_date)
                except:
                    formatted_post_date = str(post_date) if post_date else ""

            # Extract clean data
            clean_reel = {
                "reel_url": reel_url,
                "title": title,
                "post_date": formatted_post_date,  # Instagram post date
                "transcribed_at": data.get("timestamp", data.get("created_at", "")),  # When we transcribed it
                "transcript": data.get("transcription", data.get("transcript", "")),  # Note: "transcription" not "transcript"
                "caption": full_caption if full_caption else data.get("caption", data.get("description", "")),
            }

            # Show preview
            transcript_preview = clean_reel["transcript"][:80] + "..." if len(clean_reel["transcript"]) > 80 else clean_reel["transcript"]

            print(f"  ✓ Transcribed successfully")
            print(f"    Transcript: {transcript_preview}")
            print()

            return clean_reel

        elif response.status_code == 402:
            print(f"  ✗ ERROR: Insufficient credits. Please add credits to your GetTranscribe.ai account.\n")
            return {"error": "insufficient_credits", "url": reel_url}
        else:
            print(f"  ✗ ERROR: HTTP {response.status_code}")
            print(f"    Response: {response.text[:200]}\n")
            return None

    except requests.exceptions.Timeout:
        print(f"  ✗ ERROR: Request timeout (120s)\n")
        return None
    except Exception as e:
        print(f"  ✗ ERROR: {e}\n")
        return None


def transcribe_reels(reels_data: List[Dict], max_workers: int = 5, existing_data: List[Dict] = None) -> List[Dict]:
    """
    Step 2: Get REAL AI transcripts using GetTranscribe.ai API (CONCURRENT).

    Args:
        reels_data: List of Reel dictionaries with url, title, full_caption
        max_workers: Number of concurrent workers (default: 5)
        existing_data: Previously transcribed reels to append to (optional)

    Returns:
        List of dictionaries with reel_url, title, timestamp, transcript, caption
    """
    # Load already processed URLs
    processed_urls = load_processed_reels(JSON_OUTPUT)

    # Filter out already processed reels
    reels_to_process = [reel for reel in reels_data if reel["url"] not in processed_urls]

    print(f"\n{'='*70}")
    print(f"STEP 2: Transcribing Reels (GetTranscribe.ai)")
    print(f"Total reels: {len(reels_data)}")
    print(f"Already processed: {len(processed_urls)}")
    print(f"Remaining to process: {len(reels_to_process)}")
    print(f"Processing {max_workers} reels concurrently for faster results")
    print(f"{'='*70}\n")

    if not reels_to_process:
        print("✓ All reels already processed! Loading existing data...\n")
        try:
            with open(JSON_OUTPUT, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return existing_data or []

    clean_data = existing_data or []
    stop_processing = False

    # Use ThreadPoolExecutor for concurrent processing
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_reel = {
            executor.submit(transcribe_single_reel, reel_info, idx + 1, len(reels_to_process)): reel_info
            for idx, reel_info in enumerate(reels_to_process)
        }

        # Process completed tasks as they finish
        for future in as_completed(future_to_reel):
            if stop_processing:
                break

            result = future.result()

            if result:
                # Check for insufficient credits error
                if isinstance(result, dict) and result.get("error") == "insufficient_credits":
                    print("\n⚠️  Stopping processing due to insufficient credits.\n")
                    print(f"✓ Saving progress: {len(clean_data)} total reels transcribed\n")
                    stop_processing = True
                    break

                clean_data.append(result)

    print(f"✓ Successfully transcribed {len(clean_data)}/{len(reels_data)} Reels\n")
    return clean_data


# ============================================================================
# STEP 3: SAVE CLEAN JSON
# ============================================================================

def save_clean_json(data: List[Dict], output_path: str):
    """
    Save clean data (reel_url, title, timestamp, transcript, caption).
    Merges with existing data if file exists.

    Args:
        data: List of clean Reel data
        output_path: Output JSON file path
    """
    print(f"\n{'='*70}")
    print(f"STEP 3: Saving Clean Data")
    print(f"{'='*70}\n")

    try:
        # Load existing data if file exists
        existing_data = []
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
        except FileNotFoundError:
            pass

        # Merge: keep existing + add new (avoid duplicates)
        existing_urls = {reel["reel_url"] for reel in existing_data}
        new_reels = [reel for reel in data if reel["reel_url"] not in existing_urls]

        merged_data = existing_data + new_reels

        # Save merged data
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(merged_data, f, indent=2, ensure_ascii=False)

        print(f"✓ Saved: {output_path}")
        print(f"  - {len(merged_data)} Total Reels ({len(existing_data)} existing + {len(new_reels)} new)")
        print(f"  - Fields: reel_url, title, post_date, transcribed_at, transcript, caption")
        print()

    except Exception as e:
        print(f"✗ Error saving JSON: {e}\n")


# ============================================================================
# MAIN PIPELINE
# ============================================================================

def main():
    """Execute 2-step pipeline with concurrent processing."""
    # Validate required environment variables
    if not APIFY_TOKEN:
        print("Error: APIFY_TOKEN environment variable not set")
        print("Please create a .env file with your API keys (see .env.example)")
        return

    if not GETTRANSCRIBE_API_KEY:
        print("Error: GETTRANSCRIBE_API_KEY environment variable not set")
        print("Please create a .env file with your API keys (see .env.example)")
        return

    if not INSTAGRAM_USERNAME:
        print("Error: INSTAGRAM_USERNAME environment variable not set")
        print("Please set the Instagram username in your .env file")
        return

    print("\n" + "="*70)
    print("INSTAGRAM REELS TRANSCRIPTION PIPELINE")
    print("="*70)
    print(f"Target: @{INSTAGRAM_USERNAME}")
    print(f"Reels to process: {REELS_LIMIT}")
    print(f"Concurrent workers: {MAX_WORKERS}")
    if START_DATE:
        print(f"Start date: {START_DATE}")
    if END_DATE:
        print(f"End date: {END_DATE}")
    print()
    print("Step 1: Scrape Reels from Instagram (apify/instagram-reel-scraper)")
    print("Step 2: Get AI transcripts (GetTranscribe.ai API - CONCURRENT)")
    print("Step 3: Save clean JSON (reel_url, title, post_date, transcript, caption)")
    print("="*70)

    start_time = time.time()

    # Step 1: Get Reel URLs and metadata
    reels_data = get_reel_urls(INSTAGRAM_USERNAME, REELS_LIMIT)

    if not reels_data:
        print("\n" + "="*70)
        print("✗ PIPELINE FAILED")
        print("="*70)
        print("No Reels found. Check:")
        print("1. Instagram username is correct and public")
        print("2. Profile has Reels available")
        print("3. Apify credentials are valid")
        print("="*70 + "\n")
        return

    # Step 2: Transcribe Reels (using concurrent processing)
    transcribed_data = transcribe_reels(reels_data, max_workers=MAX_WORKERS)

    if not transcribed_data:
        print("\n" + "="*70)
        print("✗ PIPELINE FAILED")
        print("="*70)
        print("Transcription failed. Check:")
        print("1. GetTranscribe.ai API key is correct")
        print("2. GetTranscribe.ai account has sufficient credits")
        print("3. URLs are valid Instagram Reels")
        print("="*70 + "\n")
        return

    # Step 3: Save clean JSON
    save_clean_json(transcribed_data, JSON_OUTPUT)

    # Summary
    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = int(elapsed % 60)

    print("="*70)
    print("✓ PIPELINE COMPLETE")
    print("="*70)
    print(f"Successfully processed: {len(transcribed_data)} Reels")
    print(f"Time elapsed: {minutes}m {seconds}s")
    print()
    print("Output:")
    print(f"  📄 {JSON_OUTPUT}")
    print()
    print("Data structure:")
    print("  - reel_url: Instagram Reel link (for verification)")
    print("  - title: Video title (first line of caption)")
    print("  - post_date: When Reel was posted to Instagram")
    print("  - transcribed_at: When we transcribed it")
    print("  - transcript: Full AI-generated speech-to-text")
    print("  - caption: Original Instagram caption")
    print()
    if START_DATE or END_DATE:
        start = START_DATE or "beginning"
        end = END_DATE or datetime.now().strftime('%b %d, %Y')
        print(f"Date range: {start} to {end}")
        print()
    print("Next steps:")
    print("  1. Review transcribed data in the JSON file")
    print("  2. Adjust configuration if needed (edit .env file)")
    print("  3. Run again to process additional reels (auto-resumes)")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()
