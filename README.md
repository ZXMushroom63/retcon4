# RECLICK
### all-in-one user-friendly GUI for GSE/GBE games on Windows + Linux
<img src="web/static/gui_demo.png" alt="photo of the retcon4 gui, featuring a use of heavy screen shaders" width=450><br>

- installation instructions
  - needs python 3.14 or newer, installed for all users and added to path
  - you need these packages:
    - `pywebview`
    - `psutil`
    - install command: `python -m pip install pywebview psutil`
  - use a VPN tunnel such as Radmin or ZeroTier (needs broadcast support!), or a regular LAN
  - for LAN filesharing, install qBittorrent
  - to install, just [download the repo](https://github.com/ZXMushroom63/retcon4/archive/refs/heads/main.zip) and extract it somewhere!
  - use `launch.bat` if on windows, or `launch.sh` if on linux
- features!
  - handles identity for gbe_fork and EOS-Reimagined built-in
  - built in tools to fix connections over VPN LANs (eg: ZeroTier, Radmin, Hamachi), including custom builds of emulators
  - Thunderstore integration via the Gale mod manager (just select a profile and play!)
  - Automatic hosting for PhotonSocketServer, versions 4 and 5, so games like ROUNDS and REPO can be played offline
    - note to game patchers: if you are adding support to a game, read any `needs_photon_address.txt` file for an IPv4 of the photon server
  - qBittorrent integration, so you can quickly transfer patched gamefiles within a LAN's swarm
  - awesome graphics!
