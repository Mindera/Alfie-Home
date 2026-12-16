---
status: accepted
---

# Hosted sign-in returns on https links, not a custom URL scheme

Hosted sign-in (Shopify) sends the Shopper back to the storefront through a callback. On iOS, Android and Web, that callback is an `https://` link on the Web site's domain, not the custom scheme (`com.mindera.alfie:/oauth/callback`) that the BFF docs first showed. Shopify accepts only `https://` redirect URIs for the BFF's confidential client, so a custom scheme can't work at all. Decided in ALFMOB-584 (Q15, Q18, Q19). The working notes are in the [wayfinder map](https://github.com/Mindera/Alfie-Home/issues/2) and the [spec](https://github.com/Mindera/Alfie-Home/issues/6).

- **iOS:** the callback is caught by an ephemeral `ASWebAuthenticationSession` through an associated domain.
- **Android:** the callback is caught by a verified App Link in ephemeral Custom Tabs.
- **Web:** the callback is a route on the site.

## Two callback paths, one per kind of client

- **`/app/sign-in/callback`:** the apps' Universal Link and App Link. When no app catches it, the site shows "Return to the Alfie app to finish signing in" and never completes the sign-in.
- **`/account/sign-in/callback`:** Web's own callback.

The site serves `apple-app-site-association` and `assetlinks.json` for the app path only. An Android App Link applies to the whole device. If it covered Web's path, a Shopper signing in on the site in a phone browser, with the app installed, would land in the app. The BFF would then refuse the sign-in as started on another channel (`ERR_LOGIN_STATE_MISMATCH`). The BFF already keeps one redirect URI per channel (`CUSTOMER_LOGIN_REDIRECT_URIS`), so this needs no contract change.

## Considered options

`ASWebAuthenticationSession` can catch an https callback only from iOS 17.4, and the iOS app supported 16.0. The options were:

- **Raise the iOS minimum to 17.4 (chosen).** This drops iOS 16.0 to 17.3.
- **Rejected: keep iOS 16 with a forwarding page.** The site would bounce the https callback to `alfie://…`. That adds a hop, and it brings back the custom scheme that another app can register.
- **Rejected: keep iOS 16 and show "sign-in unavailable" below 17.4.** This leaves Hosted sign-in broken on the oldest devices that are still supported.

## Consequences

- The apps' sign-in now depends on the Web site's domain and on the site serving the two association files. A storefront deployed without the site, or on another domain, must host these files itself.
- On Android, the verified App Link also closes the BFF's "custom-scheme callbacks can be intercepted" known gap, because no other app can claim a verified https link. App-to-BFF PKCE is no longer needed for Alfie's apps.
- Going back to a custom scheme would need the platform to accept one, and would reopen that gap.
