:: WIPE
netsh advfirewall firewall delete rule name="GSE_TCP_1"
netsh advfirewall firewall delete rule name="GSE_TCP_2"
netsh advfirewall firewall delete rule name="GSE_UDP_1"
netsh advfirewall firewall delete rule name="GSE_UDP_2"
netsh advfirewall firewall delete rule name="RETCONUDP1"
netsh advfirewall firewall delete rule name="RETCONUDP2"
netsh advfirewall firewall delete rule name="RETCONTCP1"
netsh advfirewall firewall delete rule name="RETCONTCP2"
netsh advfirewall firewall delete rule name="EOSR"
netsh advfirewall firewall delete rule name="EOSR_TCPIN"
netsh advfirewall firewall delete rule name="EOSR_TCPOUT"
netsh advfirewall firewall delete rule name="qBittorrent-LSD"
netsh advfirewall firewall delete rule name="qBittorrent-TCPSEC"
netsh advfirewall firewall delete rule name="qBittorrent-UDPSEC"
netsh advfirewall firewall delete rule name="qBittorrent-TCP"
netsh advfirewall firewall delete rule name="qBittorrent-UDP"

:: INJECT
netsh advfirewall firewall add rule name="qBittorrent-LSD" dir=in action=allow protocol=UDP localport=6771 enable=yes
netsh advfirewall firewall add rule name="qBittorrent-TCPSEC" dir=in action=allow protocol=TCP localport=64268 enable=yes
netsh advfirewall firewall add rule name="qBittorrent-UDPSEC" dir=in action=allow protocol=UDP localport=64268 enable=yes
netsh advfirewall firewall add rule name="qBittorrent-TCP" dir=in action=allow protocol=TCP localport=64269 enable=yes
netsh advfirewall firewall add rule name="qBittorrent-UDP" dir=in action=allow protocol=UDP localport=64269 enable=yes
netsh advfirewall firewall add rule name="GSE_TCP_1" dir=in action=allow protocol=tcp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_TCP_2" dir=out action=allow protocol=tcp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_UDP_1" dir=in action=allow protocol=udp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_UDP_2" dir=out action=allow protocol=udp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONUDP1" dir=in action=allow protocol=udp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONUDP2" dir=out action=allow protocol=udp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONTCP1" dir=in action=allow protocol=tcp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONTCP2" dir=out action=allow protocol=tcp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR_TCPIN" dir=in action=allow protocol=tcp localport=55790 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR_TCPOUT" dir=out action=allow protocol=tcp localport=55790 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR" dir=in action=allow protocol=UDP localport=55789-55798 remoteport=any remoteip=any enable=yes

:: CHECK
netsh advfirewall firewall show rule name="qBittorrent-LSD"
netsh advfirewall firewall show rule name="qBittorrent-TCPSEC"
netsh advfirewall firewall show rule name="qBittorrent-UDPSEC"
netsh advfirewall firewall show rule name="qBittorrent-TCP"
netsh advfirewall firewall show rule name="qBittorrent-UDP"
netsh advfirewall firewall show rule name="RETCONUDP"
netsh advfirewall firewall show rule name="RETCONTCP"
netsh advfirewall firewall show rule name="GSE_TCP_1"
netsh advfirewall firewall show rule name="GSE_TCP_2"
netsh advfirewall firewall show rule name="GSE_UDP_1"
netsh advfirewall firewall show rule name="GSE_UDP_2"
netsh advfirewall firewall show rule name="EOSR_TCPIN"
netsh advfirewall firewall show rule name="EOSR_TCPOUT"
netsh advfirewall firewall show rule name="EOSR"