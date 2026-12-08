# Alfie

The vocabulary no single Alfie context owns: terms the iOS app, the Android app, the web front end and the BFF all use for the same thing. Each context's own `GLOSSARY.md` reuses these rather than redefining them.

## Language

### Customers

**Shopper**:
Anyone using an Alfie app or the site, signed in or not.
_Avoid_: user, visitor

**Customer**:
A shopper's account at the commerce platform: what a shopper signs in to. It exists whether or not the shopper is signed in.
_Avoid_: account, member, user, logged-in user

**Sign in**:
The shopper proving, on this device or in this browser, that they are a Customer, so the app or site acts for that Customer.
_Avoid_: log in, login (except when naming BFF operations)

**Sign out**:
The shopper ending their sign-in on this device or in this browser, so the app or site no longer acts for a Customer.
_Avoid_: log out, logout (except when naming BFF operations)

**Signed in**:
The app or site is acting for a Customer.
_Avoid_: logged in, authenticated

**Signed out**:
The app or site is acting for no Customer.
_Avoid_: logged out, anonymous

**Sign-in expiry**:
A Customer's sign-in ending without the shopper signing out, because the platform or the BFF ended it.
_Avoid_: session timeout, forced logout, kicked out

**Sign-in method**:
How the platform lets a shopper sign in: Password sign-in or Hosted sign-in. The platform decides, not the shopper.
_Avoid_: login type, auth flow, login flow

**Password sign-in**:
Signing in by typing an email and password into our own screen.
_Avoid_: native login, credentials login

**Hosted sign-in**:
Signing in on the platform's own page, which hands the shopper back when done.
_Avoid_: web login, OAuth login, SSO
