# The door as installed (#291): real users, the real folder, two networks. "tail" stands in for the tailnet.
{ pkgs, module, package }:
let
  key = "a-key-for-this-test-only-0123456789";
  commandKey = "a-command-key-for-this-test-0123456789";
  nixi = pkgs.writeText "desk.py" ''
    import json, os, socket, sys
    s = socket.socket(socket.AF_UNIX)
    s.bind("/run/nixi-visit/nixi.sock")
    os.chmod("/run/nixi-visit/nixi.sock", 0o660)
    s.listen(4)
    while True:
        c, _ = s.accept()
        got = json.loads(c.makefile("rb").readline())
        print(got["from"], got.get("q") or " ".join((got["cmd"], got["policy"])), flush=True)
        c.sendall(b'{"state":"no"}\n' if "q" in got else b'{"state":"done"}\n')
        c.close()
  '';
  ask = pkgs.writeShellScript "ask" ''
    exec ${pkgs.curl}/bin/curl -s -m 4 -w ' %{http_code}' -H "Authorization: Bearer ''${2-${key}}" -d '{"q":"load","look":{}}' http://$1:9189/v1/visit
  '';
  order = pkgs.writeShellScript "order" ''
    exec ${pkgs.curl}/bin/curl -s -m 4 -w ' %{http_code}' -H "Authorization: Bearer $2" -d '{"cmd":"'"$1"'","id":"0123456789abcdef0123456789abcdef","look":{}}' http://100.64.0.1:9189/v1/command
  '';
  net = n: {
    virtualisation.vlans = [ 1 2 ];
    networking.interfaces.eth1.ipv4.addresses = [ { address = "100.64.0.${n}"; prefixLength = 24; } ];
  };
in
pkgs.testers.runNixOSTest {
  name = "nixi-visit-door";
  nodes.razer = {
    imports = [ module (net "1") ];
    services.tailscale = { enable = true; interfaceName = "eth1"; };
    systemd.services.tailscaled.enable = false;
    users.users.alice.isNormalUser = true;
    users.users.mallory.isNormalUser = true;
    environment.etc."visit-key" = { text = key; mode = "0400"; };
    environment.etc."command-key" = { text = commandKey; mode = "0400"; };
    services.nixi-visit = {
      enable = true;
      address = "100.64.0.1";
      user = "alice";
      callers = [ { name = "p620"; address = "100.64.0.2"; keyFile = "/etc/visit-key"; commandKeyFile = "/etc/command-key"; commands.lock = "allow"; } ];
    };
    # the same door on every address, to see that the firewall opens one interface only
    systemd.services.nixi-visit.serviceConfig.ExecStart = pkgs.lib.mkForce
      "${pkgs.lib.getExe' package "nixi-visit"} --address 0.0.0.0 --port 9189 --user alice --caller p620=100.64.0.2 --caller lan=192.168.2.1 --commands p620=lock:allow";
    systemd.services.nixi-visit.serviceConfig.LoadCredential = [ "lan:/etc/lan-key" ];
    environment.etc."lan-key" = { text = "another-key-for-this-test-0123456789"; mode = "0400"; };
  };
  nodes.p620 = net "2";
  testScript = ''
    start_all()
    razer.wait_for_unit("nixi-visit.service")
    razer.wait_for_open_port(9189)
    p620.wait_for_unit("network.target")

    def ask(key=None, host="100.64.0.1"):
        return p620.execute(f"${ask} {host} {key or '''}")[1].strip()

    with subtest("nobody home, then the desktop user's Nixi"):
        assert ask() == '{"state":"away"} 200', ask()
        razer.succeed("systemd-run --unit=desk --uid=alice ${pkgs.python3}/bin/python3 ${nixi}")
        razer.wait_until_succeeds("test -S /run/nixi-visit/nixi.sock")
        razer.succeed("sleep 2")
        assert ask() == '{"state":"no"} 200', ask()
        razer.wait_until_succeeds("journalctl -u desk | grep 'p620 load'", timeout=20)
        assert razer.succeed("stat -c '%a %U %G' /run/nixi-visit /run/nixi-visit/nixi.sock").split("\n")[:2] == ["2750 alice nixi-visit", "660 alice nixi-visit"]

    with subtest("a command on the list reaches the desktop's Nixi, with what the list says; nothing else does"):
        def order(cmd, key="${commandKey}"):
            razer.succeed("sleep 2.1")
            return p620.execute(f"${order} {cmd} {key}")[1].strip()
        assert order("lock") == '{"state":"done"} 200'
        razer.wait_until_succeeds("journalctl -u desk | grep 'p620 lock allow'", timeout=20)
        for cmd, key in (("suspend", "${commandKey}"), ("lock", "${key}"), ("lock", "wrong")):
            got = order(cmd, key)
            assert got.endswith("403"), got
        assert ask("${commandKey}").endswith(" 403")
        razer.succeed("sleep 1; journalctl --sync")
        assert razer.succeed("journalctl -u desk | grep -cE 'p620 (lock|suspend)'").strip() == "1"

    with subtest("a wrong key"):
        assert ask("wrong").endswith(" 403")

    with subtest("the desktop user can read who may ask"):
        assert razer.succeed("su alice -c 'cat /run/nixi-visit/callers'").strip() == "p620"

    with subtest("another user reaches neither folder nor socket"):
        razer.fail("su mallory -c 'ls /run/nixi-visit'")
        razer.fail("su mallory -c 'echo x | ${pkgs.socat}/bin/socat - UNIX-CONNECT:/run/nixi-visit/nixi.sock'")

    with subtest("a socket another user made is not trusted"):
        razer.succeed("systemctl stop desk; rm /run/nixi-visit/nixi.sock; chown mallory /run/nixi-visit; chmod 2750 /run/nixi-visit")
        razer.succeed("systemd-run --unit=fake --uid=mallory ${pkgs.python3}/bin/python3 ${nixi}")
        razer.wait_until_succeeds("test -S /run/nixi-visit/nixi.sock")
        razer.succeed("sleep 2")
        assert ask() == '{"state":"slow"} 200', ask()
        razer.succeed("sleep 1; journalctl --sync")
        razer.fail("journalctl -u fake | grep 'p620 load'")

    with subtest("closed outside the tailnet interface"):
        p620.succeed("ping -c1 192.168.2.2 || ping -c1 192.168.2.1")
        other = "192.168.2.2" if "192.168.2.2" in razer.succeed("ip -4 addr show eth2") else "192.168.2.1"
        assert ask(host=other) == "000", ask(host=other)

    with subtest("a user of its own, and no key in the journal"):
        pid = razer.succeed("systemctl show -p MainPID --value nixi-visit").strip()
        assert razer.succeed(f"stat -c %U /proc/{pid}").strip() == "nixi-visit"
        razer.succeed("journalctl -u nixi-visit | grep -v '100.64.0.2' | grep listening")
        razer.fail("journalctl -u nixi-visit | grep -F -e '${key}' -e '${commandKey}'")
  '';
}
