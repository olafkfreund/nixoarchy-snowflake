# a tailnet IPv4 address: 100.64.0.0/10, and not the MagicDNS address
lib: a:
let
  o = map lib.toInt (lib.splitString "." a);
in
builtins.match "[0-9]+(\\.[0-9]+){3}" a != null
&& builtins.all (n: n <= 255) o
&& builtins.elemAt o 0 == 100
&& builtins.elemAt o 1 >= 64
&& builtins.elemAt o 1 <= 127
&& a != "100.100.100.100"
