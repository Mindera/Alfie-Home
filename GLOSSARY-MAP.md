# Glossary Map

## Contexts

- [iOS app](./Alfie-iOS/GLOSSARY.md): the storefront as the iOS app presents it to a shopper
- [Android app](./Alfie-Android/GLOSSARY.md): the storefront as the Android app presents it to a shopper
- [Web](./Alfie-Web/GLOSSARY.md): the storefront as the web front end presents it to a shopper
- [BFF](./Alfie-BFF/GLOSSARY.md): the API the apps call, the commerce platforms behind it, and checkout

## Relationships

- **iOS app → BFF** and **Android app → BFF**: the apps read catalogue, cart and checkout data through the BFF's GraphQL API
- **Web → BFF**: the web front end reads the same data through the BFF's GraphQL API
- A term lives in the context that owns the thing it names; the other contexts reuse it rather than redefine it
- A term that no single context owns goes in a `GLOSSARY.md` at this repo's root, created when the first such term is resolved
