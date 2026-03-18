import os
import sys
import time
import json
import argparse
import logging
import requests
from dotenv import load_dotenv

# Suppress basic requests logging, we want clean JSON output on stdout
logging.getLogger("urllib3").setLevel(logging.WARNING)

def get_option_chain(client_id: str, access_token: str, scrip: int, segment: str, expiry: str) -> dict:
    url = "https://api.dhan.co/v2/optionchain"
    headers = {
        "Content-Type": "application/json",
        "access-token": access_token,
        "client-id": client_id
    }
    payload = {
        "UnderlyingScrip": scrip,
        "UnderlyingSeg": segment,
        "Expiry": expiry
    }
    
    response = requests.post(url, json=payload, headers=headers, timeout=10)
    response.raise_for_status()
    return response.json()

def main():
    parser = argparse.ArgumentParser(description="Fetch Option Chain OI data from Dhan API continuously")
    parser.add_argument("--scrip", type=int, required=True, help="Underlying Scrip ID (e.g., 13 for Nifty)")
    parser.add_argument("--segment", type=str, required=True, help="Underlying Segment (e.g., IDX_I)")
    parser.add_argument("--expiry", type=str, required=True, help="Expiry Date (YYYY-MM-DD)")
    args = parser.parse_args()

    # Load environment variables from .env file
    load_dotenv()
    
    client_id = os.getenv("DHAN_CLIENT_ID", "")
    access_token = os.getenv("DHAN_ACCESS_TOKEN", "")
    
    if not client_id or not access_token:
        # Print error directly to stderr or stdout
        print(json.dumps({
            "status": "error", 
            "message": "DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN must be set in .env or environment"
        }))
        sys.exit(1)

    print(json.dumps({
        "status": "info",
        "message": f"Starting continuous fetch for scrip {args.scrip}, segment {args.segment}, expiry {args.expiry} data every 60s."
    }))
    
    # Flush stdout to ensure OpenClaw reads the startup message immediately
    sys.stdout.flush()

    while True:
        try:
            data = get_option_chain(client_id, access_token, args.scrip, args.segment, args.expiry)
            
            output = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "status": "success",
                "scrip": args.scrip,
                "expiry": args.expiry,
                "data": data.get("data", {})
            }
            # Print JSON on a single line
            print(json.dumps(output))
            
        except requests.exceptions.RequestException as e:
            error_output = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "status": "error",
                "message": f"Network or API Error: {str(e)}"
            }
            print(json.dumps(error_output))
        except Exception as e:
            error_output = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "status": "error",
                "message": f"Unexpected Error: {str(e)}"
            }
            print(json.dumps(error_output))

        # Always flush buffer so the external agent (OpenClaw) receives the line
        sys.stdout.flush()
        
        # Sleep for 60 seconds before fetching the next cycle
        time.sleep(60)

if __name__ == "__main__":
    main()
