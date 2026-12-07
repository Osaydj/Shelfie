<p align="center">
  <a href="https://shelfie.streamlit.app"><img src="docs/img/banner.png" alt="Shelfie: free product-photo studio" width="100%"></a>
</p>

<p align="center">
  <a href="https://shelfie.streamlit.app"><img src="https://img.shields.io/badge/Open%20the%20app-shelfie.streamlit.app-FF5B3A?style=for-the-badge" alt="Open the app"></a>
  <img src="https://img.shields.io/badge/price-free-2BB673?style=for-the-badge" alt="Free">
  <img src="https://img.shields.io/badge/sign--up-none-14161A?style=for-the-badge" alt="No sign-up">
  <img src="https://img.shields.io/badge/watermark-none-14161A?style=for-the-badge" alt="No watermark">
</p>

## Turn a phone photo into a listing photo

Marketplaces want clean product photos: a pure white background for Amazon's main image, the product filling the frame, the right size for zoom. Getting there usually means a studio, a photographer, or a paid background-removal subscription that charges per image or adds a watermark.

**Shelfie does it free, in the browser.** Upload a photo and it cuts the product out with an AI model, cleans the edges, puts it on a studio backdrop with a real-looking shadow, and sizes it for the marketplace you choose. Then it checks the result against the listing rules before you download it.

<p align="center"><img src="docs/img/outputs.png" alt="One phone photo in, four listing photos out" width="100%"></p>

## Four tools

| | Tool | What it does |
|---|---|---|
| 01 | **Studio** | Cut out one product. Pick a backdrop (white, studio sweep, colour, gradient, blurred original, your own photo, transparent), add a contact shadow, drop shadow or reflection, touch it up, and download it sized for any marketplace, or for all of them at once as a ZIP. |
| 02 | **Batch** | Up to 20 photos in one matching style. Every photo is cut out, styled the same way and checked, then zipped. |
| 03 | **Color variants** | Show one product in up to 8 colours without reshooting it. Shelfie finds the product's main material and keeps labels, screens, soles and props as they are. You can tick exactly which parts change. |
| 04 | **Listing checker** | Upload a finished photo and see if it passes: size, pure white background, 85% fill, nothing cut off. If it fails, one click fixes it. |

## Studio

Change anything on the left and the photo on the right updates, with the listing checks underneath.

<p align="center"><img src="docs/img/studio.png" alt="Shelfie Studio" width="100%"></p>

## Color variants

The colour change keeps the product's own shading and highlights, so a black headset becomes a believable red one, not a flat red shape.

<p align="center"><img src="docs/img/variants.png" alt="Shelfie colour variants" width="100%"></p>

## Listing checker

It finds the real product with the AI cutout, so it measures the product, not the background.

<p align="center"><img src="docs/img/checker.png" alt="Shelfie listing checker" width="100%"></p>

## How the cutout stays accurate

- **Three-pass vote.** The IS-Net model looks at each photo three ways (as is, mirrored, and in grey) and keeps only what at least two passes agree on. Glossy and reflective parts that a single pass leaves half see-through come out solid, and stray blobs are dropped.
- **Clean edges.** Edge pixels take their colour from the product, not the old background, and the backdrop's colour cast is taken off the product's edges.
- **Honest checks.** Shelfie warns when the product runs off the edge of the photo you uploaded, because no cutout can bring back what the camera didn't capture.

Every change to the engine was tested on a mixed set of product photos (shoes, bottles, jars, a watch, headphones, glass) and kept only if it helped all of them.

## Formats

| Preset | Size | Notes |
|---|---|---|
| Amazon main image | 2000 × 2000 | Pure white, product fills 85% |
| eBay | 1600 × 1600 | |
| Shopify / Etsy square | 2048 × 2048 | Keeps a collection grid consistent |
| Instagram post | 1080 × 1350 | 4:5 |
| Instagram / TikTok story | 1080 × 1920 | 9:16 |
| Facebook Marketplace | 1080 × 1080 | |
| Custom | any | |

Downloads as PNG, JPG or WEBP at full resolution. iPhone HEIC photos work too.

## Privacy

Photos are processed in memory on the server and never saved. Nothing is kept after you close the page.

## Built with

Python · Streamlit · ONNX Runtime with the open IS-Net segmentation model · Pillow · NumPy

## Developer

Built by **Osayd Jahanzeb**. Part of a series of free, polished tools that replace software people usually pay for. See also [DocLane](https://github.com/Osaydj/DocLane), a free PDF and OCR toolkit.

Sample photo by C D-X on [Unsplash](https://unsplash.com/photos/PDX_a_82obo).

## License

All rights reserved. The code is public to view; it is not open source. The hosted app at [shelfie.streamlit.app](https://shelfie.streamlit.app) is free to use. See [LICENSE](LICENSE).
