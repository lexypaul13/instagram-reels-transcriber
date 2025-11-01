# Instagram Reels Transcription Pipeline

Automated pipeline to scrape Instagram Reels and generate AI-powered transcripts using concurrent processing for maximum speed.

## Features

- 🚀 **Concurrent Processing**: 5x faster than sequential processing (processes 5 reels simultaneously)
- 📝 **AI Transcription**: Uses GetTranscribe.ai for accurate speech-to-text
- ⏸️ **Auto-Resume**: Automatically resumes from where it stopped if interrupted
- 📅 **Date Filtering**: Filter reels by date range
- 🔧 **Configurable**: All settings via environment variables
- 💾 **Clean Output**: Structured JSON with URL, title, transcript, caption, and timestamps

## Performance

- **Sequential approach**: ~500s for 250 reels (2s delay each)
- **This pipeline**: ~100-150s for 250 reels (5 concurrent workers)

## Prerequisites

- Python 3.7+
- [Apify](https://apify.com/) account and API token
- [GetTranscribe.ai](https://gettranscribe.ai/) account and API key
- Instagram account must be public

## Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/instagram-reels-transcriber.git
   cd instagram-reels-transcriber
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```

4. **Edit `.env` file with your credentials**
   ```bash
   # Required
   APIFY_TOKEN=your_apify_token_here
   GETTRANSCRIBE_API_KEY=your_gettranscribe_api_key_here
   INSTAGRAM_USERNAME=target_instagram_username

   # Optional
   REELS_LIMIT=250
   MAX_WORKERS=5
   START_DATE=2024-01-01
   END_DATE=
   JSON_OUTPUT=instagram_reels_transcribed.json
   ```

## Usage

### Basic Usage

```bash
python instagram_reels_transcriber.py
```

### Configuration Options

Edit your `.env` file to customize:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `APIFY_TOKEN` | ✅ Yes | - | Your Apify API token |
| `GETTRANSCRIBE_API_KEY` | ✅ Yes | - | Your GetTranscribe.ai API key |
| `INSTAGRAM_USERNAME` | ✅ Yes | - | Instagram username to scrape (without @) |
| `REELS_LIMIT` | No | 250 | Maximum number of reels to process |
| `MAX_WORKERS` | No | 5 | Concurrent workers (3-10 recommended) |
| `START_DATE` | No | - | Start date filter (YYYY-MM-DD format) |
| `END_DATE` | No | - | End date filter (YYYY-MM-DD format) |
| `JSON_OUTPUT` | No | `instagram_reels_transcribed.json` | Output filename |

### Example Scenarios

**Scrape all reels from a specific date:**
```env
START_DATE=2024-08-01
END_DATE=
```

**Process only 50 reels:**
```env
REELS_LIMIT=50
```

**Increase speed (more concurrent workers):**
```env
MAX_WORKERS=10
```

## Output Format

The pipeline generates a JSON file with the following structure:

```json
[
  {
    "reel_url": "https://www.instagram.com/p/ABC123/",
    "title": "Video title from caption",
    "post_date": "2024-10-29T16:20:22.000Z",
    "transcribed_at": "2024-10-31T16:33:32.321Z",
    "transcript": "Full AI-generated transcript of the audio...",
    "caption": "Original Instagram caption text"
  }
]
```

## How It Works

### Step 1: Scrape Instagram Reels
- Uses Apify's Instagram Reel Scraper to extract reel URLs and metadata
- Filters by date range if specified
- Extracts title, caption, and post date

### Step 2: Transcribe Audio (Concurrent)
- Processes multiple reels simultaneously using ThreadPoolExecutor
- Calls GetTranscribe.ai API for each reel
- Handles errors gracefully (continues processing other reels)
- Auto-detects insufficient credits and stops

### Step 3: Save Results
- Merges with existing data (prevents duplicates)
- Saves to JSON file
- Supports auto-resume on subsequent runs

## Troubleshooting

### "Error: APIFY_TOKEN environment variable not set"
- Make sure you created a `.env` file (copy from `.env.example`)
- Verify your `.env` file contains `APIFY_TOKEN=your_actual_token`

### "Insufficient credits" error
- Add credits to your GetTranscribe.ai account
- The pipeline will save progress before stopping
- Run again after adding credits to resume

### Slow processing
- Increase `MAX_WORKERS` (try 7-10)
- Be aware that higher values may hit API rate limits

### No reels found
- Verify the Instagram username is correct and public
- Check if the profile has reels in the specified date range
- Verify your Apify account has sufficient credits

## API Costs

- **Apify**: ~$0.001-0.01 per reel (Instagram Reel Scraper actor)
- **GetTranscribe.ai**: Check pricing at [gettranscribe.ai/pricing](https://gettranscribe.ai/pricing)

## License

MIT License - see LICENSE file for details

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Acknowledgments

- [Apify](https://apify.com/) for Instagram scraping infrastructure
- [GetTranscribe.ai](https://gettranscribe.ai/) for AI transcription services

## Support

For issues or questions:
- Open an issue on GitHub
- Check existing issues for solutions
- Review the troubleshooting section above

---

**Note**: This tool is for educational and research purposes. Always respect Instagram's Terms of Service and the content creator's rights.
