# Nixi's own pictures against a real Hyprland (#322): a private window is black in them, and nowhere else.
# By hand, not in CI (it downloads a desktop):  nix build --impure -f tests/vm/black_out.nix -L
let
  pkgs = (builtins.getFlake "nixpkgs").legacyPackages.${builtins.currentSystem};
  look = pkgs.writeText "look.py" ''
    import json, os, subprocess, sys, threading, time
    sys.path.insert(0, os.environ["NIXI_APP"])
    import numpy as np
    from PIL import Image
    import server as s

    def hy(*args): return subprocess.run(["hyprctl", *args], capture_output=True, text=True).stdout.strip()
    def do(what): return hy("dispatch", "hl.dsp." + what)
    def win(title): return next(c for c in json.loads(hy("clients", "-j")) if c["title"] == title)
    def box(w): (x, y), (b, h) = w["at"], w["size"]; return x + 16, y + 16, x + b - 16, y + h - 16
    def pixels(path): return np.asarray(Image.open(path).convert("RGB")).astype(int)
    def inside(im, b): return im[b[1]:b[3], b[0]:b[2]]
    def red(a): return int(((a[..., 0] > 110) & (a[..., 1] < 90) & (a[..., 2] < 90)).sum())
    def green(a): return int(((a[..., 1] > 110) & (a[..., 0] < 90)).sum())
    def black(a): return int((a.max(axis=-1) < 30).sum())
    def ok(name, good, *seen):
        print("ok  " if good else "FAIL", name, *seen)
        if not good: sys.exit(1)

    P, G = win("Private Browsing"), win("plain")
    A = P["address"]
    def held(): return hy("getprop", "address:" + A, "no_screen_share")

    if sys.argv[1:] == ["hold"]:
        do("focus({ workspace = 2 })"); time.sleep(4)
        s._draw_black(A, "1"); ok("held for the look at the monitor", held() == "true")
        b = box(P); open("/tmp/middle", "w").write(f"{(b[0] + b[2]) // 2} {(b[1] + b[3]) // 2}"); sys.exit()
    if sys.argv[1:] == ["let-go"]:
        s._draw_black(A, "unset"); ok("let go", held() == "false"); sys.exit()

    subprocess.run(["grim", "/tmp/before.png"], check=True)
    im = pixels("/tmp/before.png"); n = inside(im, box(P)).shape[0] * inside(im, box(P)).shape[1]
    ok("without Nixi the window is red", red(inside(im, box(P))) > .95 * n, red(inside(im, box(P))), "of", n)

    for by in ("user", "claude"):
        got = s.capture("screen", by=by); im = pixels(got["path"])
        ok(f"screen for {by}: black, and the other window green", black(inside(im, box(P))) == n and green(inside(im, box(G))) > .95 * n, black(inside(im, box(P))), green(inside(im, box(G))))
        ok("the note", got.get("note") == s.SHOT_BLACK); ok("as before", held() == "false")

    run = s._run
    x, y, x2 = P["at"][0] + 100, P["at"][1] + 100, G["at"][0] + 300
    area = f"{x},{y} {x2 - x}x300\n".encode()
    def choose(cmd, **kw): return subprocess.CompletedProcess(cmd, 0, area, b"") if cmd[0] == "slurp" else run(cmd, **kw)
    s._run = choose
    data, hidden = s.capture_screen("region"); open("/tmp/region.jpg", "wb").write(data); im = pixels("/tmp/region.jpg")
    edge = P["at"][0] + P["size"][0] - x
    ok("a region across both", hidden and black(im[:, :edge - 16]) == 300 * (edge - 16) and green(im[:, G["at"][0] - x + 16:]) > .95 * 300 * (x2 - G["at"][0] - 16), im.shape)

    s._run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, b"", b"no") if cmd[0] == "grim" else run(cmd, **kw)
    try: s.capture("screen"); ok("a failed picture says so", False)
    except RuntimeError as e: ok("a failed picture says so, and the window is as before", held() == "false", e)
    s._run = run

    do(f'window.move({{ window = "address:{A}", workspace = 2, follow = false }})'); time.sleep(3)
    def slide(stop):
        while not stop.is_set():
            for to in (2, 1): do(f"focus({{ workspace = {to} }})"); stop.wait(2.5)
    def series(seconds):
        stop = threading.Event(); t = threading.Thread(target=slide, args=(stop,)); t.start(); end, got, refused = time.time() + seconds, [], []
        while time.time() < end:
            try: got.append(pixels(s.capture("screen")["path"]))
            except RuntimeError as e: refused.append(str(e))
        stop.set(); t.join(); return got, refused
    got, refused = series(25)
    below = lambda im: im[120:]                                  # (Hyprland's own red line of warnings is at the top)
    def left(im):                                                # where the black box begins, if it is there
        x = np.nonzero((below(im).max(axis=-1) < 12).mean(axis=0) > .8)[0]
        return int(x[0]) if len(x) else -1
    places = {left(im) for im in got}
    def columns(im): a = below(im); return int(((a[..., 0] > 110) & (a[..., 1] < 90) & (a[..., 2] < 90)).any(axis=0).sum())
    # one column: Hyprland rounds the box and the window apart while they slide, so a line of pixels at the edge can show
    ok("sliding in and out: no red but one line at the edge", got and max(map(columns, got)) <= 1, len(got), "pictures", len(refused), "refused", "columns", sorted({columns(im) for im in got}))
    ok("seen black at several places on its way", len(places - {-1}) >= 3, sorted(places))

    s._draw_black = lambda *a: None
    do("focus({ workspace = 1 })"); time.sleep(3)
    got, refused = series(10)
    ok("when Hyprland can't draw it black there is no picture", not got and refused, len(refused), set(refused))
  '';
  app = builtins.path { path = ../../app; name = "nixi-app"; };
in
pkgs.testers.runNixOSTest {
  name = "nixi-black-out";
  extraPythonPackages = p: [ p.pillow ];
  skipLint = true;
  skipTypeCheck = true; # the script defines its helpers from the client list
  nodes.machine = { pkgs, ... }: {
    virtualisation = { memorySize = 3072; cores = 4; qemu.options = [ "-vga none" "-device virtio-gpu-pci" ]; };
    hardware.graphics.enable = true;
    programs.hyprland.enable = true;
    users.users.t.isNormalUser = true;
    environment.systemPackages = [ pkgs.foot pkgs.grim pkgs.slurp (pkgs.python3.withPackages (p: [ p.pillow p.numpy ])) ];
    environment.etc."look.py".source = look;
    # a plain grey background (the default wallpaper is a random one, with red in it) and a slide of three seconds
    environment.etc."hypr.lua".text = ''
      hl.config({ misc = { force_default_wallpaper = 0, disable_hyprland_logo = true, disable_splash_rendering = true, background_color = "rgb(606060)" },
                  animations = { enabled = true } })
      hl.animation({ leaf = "workspaces", enabled = true, speed = 30, bezier = "default", style = "slide" })
    '';
    services.greetd = {
      enable = true;
      settings.default_session = { user = "t"; command = "${pkgs.writeShellScript "start" "export LIBGL_ALWAYS_SOFTWARE=1; exec Hyprland -c /etc/hypr.lua >/tmp/hypr.log 2>&1"}"; };
    };
  };
  testScript = ''
    import shlex

    def user(cmd):
        rc, out = machine.execute("su t -c " + shlex.quote("export XDG_RUNTIME_DIR=/run/user/1000 HOME=/home/t NIXI_APP=${app}; "
            "export HYPRLAND_INSTANCE_SIGNATURE=$(ls $XDG_RUNTIME_DIR/hypr | head -1); "
            "export WAYLAND_DISPLAY=$(cd $XDG_RUNTIME_DIR; ls -d wayland-* | grep -v lock | head -1); " + cmd), timeout=240)
        print(out)
        assert rc == 0, cmd
        return out

    def screen_is_red():
        machine.screenshot("monitor")
        from PIL import Image
        im = Image.open(machine.out_dir / "monitor.png").convert("RGB")
        x, y = map(int, user("cat /tmp/middle").split())
        return im.getpixel((x, y))[0] > 120

    machine.wait_until_succeeds("ls /run/user/1000/hypr/*/.socket.sock", timeout=90)
    machine.sleep(5)
    for title, color in (("Private Browsing", "ff0000"), ("plain", "00ff00")):
        user(f"setsid foot -T '{title}' -o colors-dark.background={color} sleep 9999 >/dev/null 2>&1 &")
        machine.sleep(3)
    user("python3 /etc/look.py")
    user("python3 /etc/look.py hold")
    assert screen_is_red(), "the monitor itself must still show the window"
    user("python3 /etc/look.py let-go")
  '';
}
