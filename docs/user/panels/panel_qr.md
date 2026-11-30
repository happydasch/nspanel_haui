---
title: Panel QR Code
description: QR Code panel — a QR code for joining your Wi-Fi
---

# Panel QR-Code

<img src="../../assets/screens/landscape/qr.png" alt="qr panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/qr.png" alt="qr panel, portrait" width="142" height="213">

## About

The QR code panel shows a QR code that guests scan to join your Wi-Fi. It has two sizes: a large code on its own, or a smaller code with the network name and password beside it.

## How to configure

| Option | Default | Description |
|--------|---------|-------------|
| **WiFi SSID** | | The name of the Wi-Fi network. Required. |
| **WiFi password** | | The password of the network. |
| **Show big code** | Off | Open the panel with the large code. |
| **Show network info** | On | Show the network name and password as text beside the small code. |
| **Text items** | — | Up to 2 entities whose values are shown beside the small code. They replace the network name and password. |

The QR code is built from the name and the password in the standard Wi-Fi format:

```
WIFI:S:<SSID>;T:WPA;P:<PASSWORD>;;
```

## How it behaves

- **Tap the code** to switch between the large and the small size. The zoom button in the header does the same.
- **The idle page waits** while the large code is shown, whether it was opened with a tap on the code or with the zoom button: it does not open, so guests have time to scan it.
- **The display stays lit** while the large code is shown: it does not dim or turn off
  underneath the phone that is scanning it. The small code dims like any other panel.
- An item value longer than 19 characters continues on a second line.
