name: Make reading voices (AI4Bharat, on GitHub)
# The app sends an article here when you open it (repository_dispatch 'voice'); a few minutes later its
# AI4Bharat audio is on the 'voice' branch and plays at once. Every morning: the next passages of the day.
on:
  repository_dispatch:
    types: [voice]
  schedule:
    - cron: '17 20 * * *'      # 01:47 IST
  workflow_dispatch:
permissions:
  contents: write
jobs:
  voice:
    runs-on: ubuntu-latest
    timeout-minutes: 50
    steps:
      - uses: actions/checkout@v4
        with:
          sparse-checkout: |
            tts
            voice.py
            passages.json
            picks.json
          sparse-checkout-cone-mode: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: pip
          cache-dependency-path: voice.py
      - run: pip install -q numpy onnxruntime
      - name: The voices already made
        run: |
          URL="https://x-access-token:${{ github.token }}@github.com/${{ github.repository }}.git"
          git clone -q --depth 1 --branch voice "$URL" vb || (rm -rf vb && mkdir -p vb && cd vb && git init -q -b voice && git remote add origin "$URL")
      - name: The request
        if: github.event_name == 'repository_dispatch'
        env:
          REQ: ${{ toJSON(github.event.client_payload) }}
        run: printf '%s' "$REQ" > req.json
      - name: Speak
        run: |
          ARGS="--out vb"
          [ -f req.json ] && ARGS="$ARGS --req req.json"
          [ "${{ github.event_name }}" != "repository_dispatch" ] && ARGS="$ARGS --daily"
          python3 voice.py $ARGS
      - name: Keep them
        run: |
          cd vb
          git config user.name "voice"; git config user.email "voice@users.noreply.github.com"
          git add -A
          git diff --cached --quiet && exit 0
          git commit -q -m "voices $(date -u +%F_%H%M)"
          if [ "${{ github.event_name }}" != "repository_dispatch" ]; then
            # once a day: one fresh commit, so old removed audio stops taking space
            git checkout -q --orphan fresh && git commit -q -m "voices (fresh) $(date -u +%F)" && git push -q -f origin fresh:voice && exit 0
          fi
          for i in 1 2 3 4 5; do git pull -q --rebase -X theirs origin voice 2>/dev/null; git push -q origin HEAD:voice && exit 0; sleep $((i*7)); done
          exit 1