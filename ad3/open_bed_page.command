#!/bin/bash
# Double-click to open the read-only Adventurer 3 bed test page in your browser.
# Close this Terminal window (or press Ctrl+C) to stop it.
cd "$(dirname "$0")"
PORT=8765
URL="http://localhost:$PORT"
up() { curl -s -o /dev/null --max-time 1 "$URL/"; }

if up; then
    echo "Status page is already running."
    open "$URL/bed"
    exit 0
fi

echo "Starting the Adventurer 3 status page (read-only)..."
python3 ad3_status.py &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT

# wait up to 10 s for it to answer before opening the browser
for i in $(seq 1 20); do
    if up; then break; fi
    if ! kill -0 $SERVER 2>/dev/null; then
        echo ""
        echo "The status program stopped unexpectedly (see the message above)."
        read -p "Press Return to close this window."
        exit 1
    fi
    sleep 0.5
done

if ! up; then
    echo "The status page didn't start within 10 seconds."
    read -p "Press Return to close this window."
    exit 1
fi

open "$URL/bed"
echo ""
echo "Open in your browser: $URL/bed"
echo "Leave this window open while you watch. Close it or press Ctrl+C to stop."
wait $SERVER
