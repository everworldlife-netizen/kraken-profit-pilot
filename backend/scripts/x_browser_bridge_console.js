/*
Paste this into the Chrome DevTools console on an X search page, for example:
https://x.com/search?q=Bitcoin%20BTC&f=live

It reads visible tweet text from the current authenticated browser page and
pushes it to the local backend bridge every minute. Run one tab per pair if
you want multiple pairs updated at the same time.
*/
(() => {
  const pair = window.prompt("Kraken pair for this X search tab", "BTC/USD") || "BTC/USD";
  const token = window.prompt("X_BRIDGE_TOKEN from backend/.env", "") || "";
  const endpoint = "http://127.0.0.1:8000/api/internal/x_push";

  function readTweets() {
    const nodes = Array.from(document.querySelectorAll('[data-testid="tweetText"]'));
    return Array.from(new Set(nodes.map((node) => node.innerText.trim()).filter(Boolean))).slice(0, 30);
  }

  async function pushTweets() {
    const tweets = readTweets();
    if (!tweets.length) {
      console.info(`[Kraken Profit Pilot] No visible tweets for ${pair} yet.`);
      return;
    }
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Bridge-Token": token },
      body: JSON.stringify({ pair, tweets }),
    });
    console.info(`[Kraken Profit Pilot] Pushed ${tweets.length} tweets for ${pair}`, await response.json());
  }

  window.__krakenProfitPilotBridge = window.setInterval(pushTweets, 60_000);
  pushTweets();
})();
