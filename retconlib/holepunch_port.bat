:: WIPE
netsh advfirewall firewall delete rule name="GSE_TCP_1"
netsh advfirewall firewall delete rule name="GSE_TCP_2"
netsh advfirewall firewall delete rule name="GSE_UDP_1"
netsh advfirewall firewall delete rule name="GSE_UDP_2"

netsh advfirewall firewall delete rule name="RETCONUDP"
netsh advfirewall firewall delete rule name="RETCONTCP"

netsh advfirewall firewall delete rule name="EOSR"
netsh advfirewall firewall delete rule name="EOSR_TCPIN"
netsh advfirewall firewall delete rule name="EOSR_TCPOUT"

:: INJECT
netsh advfirewall firewall add rule name="GSE_TCP_1" dir=in action=allow protocol=tcp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_TCP_2" dir=out action=allow protocol=tcp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_UDP_1" dir=in action=allow protocol=udp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="GSE_UDP_2" dir=out action=allow protocol=udp localport=47584-47589 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONUDP" dir=in action=allow protocol=udp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="RETCONTCP" dir=out action=allow protocol=tcp localport=1337 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR_TCPIN" dir=in action=allow protocol=tcp localport=55790 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR_TCPOUT" dir=out action=allow protocol=tcp localport=55790 remoteport=any remoteip=any enable=yes
netsh advfirewall firewall add rule name="EOSR" dir=in action=allow protocol=UDP localport=55789-55798 remoteport=any remoteip=any enable=yes

:: CHECK
netsh advfirewall firewall show rule name="RETCONUDP"
netsh advfirewall firewall show rule name="RETCONTCP"
netsh advfirewall firewall show rule name="GSE_TCP_1"
netsh advfirewall firewall show rule name="GSE_TCP_2"
netsh advfirewall firewall show rule name="GSE_UDP_1"
netsh advfirewall firewall show rule name="GSE_UDP_2"
netsh advfirewall firewall show rule name="EOSR_TCPIN"
netsh advfirewall firewall show rule name="EOSR_TCPOUT"
netsh advfirewall firewall show rule name="EOSR"