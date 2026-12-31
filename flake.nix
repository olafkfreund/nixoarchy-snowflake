{
  description = "Nixi desktop companion";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forSystems = nixpkgs.lib.genAttrs systems;
    in
    {
      packages = forSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          nixi-companion = pkgs.callPackage ./nix/package.nix {
            revision = self.rev or self.dirtyRev or "unavailable";
          };
          nixi-status = pkgs.callPackage ./nix/status.nix { };
          nixi-visit = pkgs.callPackage ./nix/visit.nix { };
          nixi-whatsapp-bridge = pkgs.callPackage ./nix/whatsapp-bridge.nix { };
        in
        {
          inherit nixi-companion nixi-status nixi-visit nixi-whatsapp-bridge;
          default = nixi-companion;
        }
      );

      nixosModules.status = import ./nix/status-module.nix self;
      nixosModules.visit = import ./nix/visit-module.nix self;

      # lib.<system>.mkCompanionPlugin { src, pname }: a plugin folder whose manifest is checked at build time (#149)
      lib = forSystems (system: {
        mkCompanionPlugin = nixpkgs.legacyPackages.${system}.callPackage ./nix/plugin.nix { };
      });

      # nix build .#examples.party-hat-plus: every folder in plugins/examples/
      legacyPackages = forSystems (
        system:
        let
          mk = nixpkgs.legacyPackages.${system}.callPackage ./nix/plugin.nix { };
          dir = ./plugins/examples;
        in
        {
          examples = nixpkgs.lib.mapAttrs (name: _: mk {
            pname = name;
            src = dir + "/${name}";
          }) (nixpkgs.lib.filterAttrs (_: t: t == "directory") (builtins.readDir dir));
        }
      );

      # nix develop -c python3 -B tests/test_plugin_sandbox.py: the sandbox tests run, or the run fails (#190)
      devShells = forSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          base = [
            (pkgs.python3.withPackages (p: [ p.pygobject3 ]))
            pkgs.dbus
            pkgs.bubblewrap
            pkgs.passt
            pkgs.iproute2
          ];
        in
        {
          default = pkgs.mkShell {
            packages = base ++ [ pkgs.go ];
            NIXI_SANDBOX_TESTS = "require";
          };
          # CI (#63): the default tools plus a browser, node and ffmpeg for the fit and docs tests
          ci = pkgs.mkShell {
            packages = base ++ [ pkgs.chromium pkgs.nodejs pkgs.ffmpeg ];
            NIXI_SANDBOX_TESTS = "require";
            NIXI_DOCS_ALL = "1";
          };
        }
      );

      checks = forSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          mk = pkgs.callPackage ./nix/plugin.nix { };
          broken = pkgs.testers.testBuildFailure (mk {
            pname = "broken-plugin";
            src = ./tests/fixtures/plugins/broken;
          });

          # a minimal host with the status module; extra = module attrs merged over the valid values
          host =
            extra:
            nixpkgs.lib.nixosSystem {
              system = "x86_64-linux";
              modules = [
                self.nixosModules.status
                {
                  services.tailscale.enable = true;
                  services.nixi-status = {
                    enable = true;
                    address = "100.118.96.32";
                    allowedCallers = [ "100.69.100.115" ];
                    tokenFile = "/run/agenix/nixi-status-token";
                  };
                  fileSystems."/" = {
                    device = "none";
                    fsType = "tmpfs";
                  };
                  boot.loader.grub.enable = false;
                  system.stateVersion = "25.05";
                }
                extra
              ];
            };
          # the same for the door for visits (#291)
          visitHost =
            extra:
            nixpkgs.lib.nixosSystem {
              system = "x86_64-linux";
              modules = [
                self.nixosModules.visit
                {
                  services.tailscale.enable = true;
                  services.nixi-visit = {
                    enable = true;
                    address = "100.118.96.32";
                    user = "alice";
                    callers = [ { name = "p620"; address = "100.69.100.115"; keyFile = "/run/agenix/nixi-visit-key"; } ];
                  };
                  users.users.alice.isNormalUser = true;
                  fileSystems."/" = {
                    device = "none";
                    fsType = "tmpfs";
                  };
                  boot.loader.grub.enable = false;
                  system.stateVersion = "25.05";
                }
                extra
              ];
            };
          visitGood = visitHost { };
          visitBad =
            let
              force = nixpkgs.lib.mkForce;
              c = { name = "p620"; address = "100.69.100.115"; keyFile = "/run/agenix/nixi-visit-key"; };
              callers = l: { services.nixi-visit.callers = force l; };
            in
            [
              [ { services.nixi-visit.address = force null; } "address must be" ]
              [ { services.nixi-visit.address = force "0.0.0.0"; } "address must be" ]
              [ { services.nixi-visit.user = force null; } "user must be" ]
              [ { services.nixi-visit.user = force "root"; } "user must be" ]
              [ { services.nixi-visit.user = force "nobody-here"; } "user must be" ]
              [ (callers [ ]) "must not be empty" ]
              [ (callers [ (c // { address = "192.168.1.65"; }) ]) "callers addresses must be" ]
              [ (callers [ c (c // { name = "p510"; keyFile = "/run/agenix/other"; }) ]) "of their own" ]
              [ (callers [ c (c // { name = "p510"; address = "100.64.0.9"; }) ]) "of their own" ]
              [ { services.tailscale.enable = force false; } "requires services.tailscale.enable" ]
              [ (callers [ (c // { commands.lock = "ask"; }) ]) "need a commandKeyFile" ]
              [ (callers [ (c // { commands.lock = "ask"; commandKeyFile = c.keyFile; }) ]) "of their own" ]
            ];
          # what a caller may start (#298): in the arguments and the credentials, and a click can't be waived for every command
          visitCommands = commands: (visitHost {
            services.nixi-visit.callers = nixpkgs.lib.mkForce [ { name = "p620"; address = "100.69.100.115"; keyFile = "/run/agenix/nixi-visit-key"; commandKeyFile = "/run/agenix/command-key"; inherit commands; } ];
          }).config.systemd.services.nixi-visit.serviceConfig;
          visitWaived = map (n: builtins.tryEval (builtins.deepSeq (visitCommands { ${n} = "allow"; }).ExecStart true)) [ "suspend" "restart-nixi" "rm" ];
          visitStore = builtins.tryEval (
            builtins.deepSeq (visitHost {
              services.nixi-visit.callers = nixpkgs.lib.mkForce [ { name = "p620"; address = "100.69.100.115"; keyFile = "${./flake.nix}"; } ];
            }).config.systemd.services.nixi-visit.serviceConfig.LoadCredential true
          );
          failed = c: map (a: a.message) (builtins.filter (a: !a.assertion) c.config.assertions);
          good = host { };
          fw = good.config.networking.firewall;
          # (name, module override, expected failing message fragment)
          bad = {
            no-address = [ { services.nixi-status.address = nixpkgs.lib.mkForce null; } "address must be set" ];
            no-token = [ { services.nixi-status.tokenFile = nixpkgs.lib.mkForce null; } "tokenFile must be set" ];
            no-callers = [ { services.nixi-status.allowedCallers = nixpkgs.lib.mkForce [ ]; } "must not be empty" ];
            lan-caller = [ { services.nixi-status.allowedCallers = nixpkgs.lib.mkForce [ "192.168.1.65" ]; } "allowedCallers entries must be" ];
            magicdns-caller = [ { services.nixi-status.allowedCallers = nixpkgs.lib.mkForce [ "100.100.100.100" ]; } "allowedCallers entries must be" ];
            no-tailscale = [ { services.tailscale.enable = nixpkgs.lib.mkForce false; } "requires services.tailscale.enable" ];
          };
          badOk = nixpkgs.lib.all (
            n:
            let
              r = builtins.elemAt bad.${n} 0;
              want = builtins.elemAt bad.${n} 1;
              msgs = failed (host r);
            in
            builtins.length msgs == 1 && nixpkgs.lib.hasInfix want (builtins.head msgs)
          ) (builtins.attrNames bad);
        in
        {
          # a deliberately broken manifest must fail the build, and say why
          broken-manifest-fails = pkgs.runCommand "broken-manifest-fails" { } ''
            grep -q "unknown key: surprise" ${broken}/testBuildFailure.log
            touch $out
          '';

          nixi-plugin-template = mk {
            pname = "nixi-plugin-template";
            src = ./skills/nixi-plugin/template;
          };

          status-module =
            assert failed good == [ ];
            assert fw.interfaces.tailscale0.allowedTCPPorts == [ 9188 ];
            assert !(builtins.elem 9188 fw.allowedTCPPorts);
            pkgs.writeText "nixi-status.service" good.config.systemd.units."nixi-status.service".text;

          status-module-assertions =
            assert badOk;
            pkgs.runCommand "status-module-assertions" { } "touch $out";

          visit-module =
            assert failed visitGood == [ ];
            assert visitGood.config.networking.firewall.interfaces.tailscale0.allowedTCPPorts == [ 9189 ];
            assert !(builtins.elem 9189 visitGood.config.networking.firewall.allowedTCPPorts);
            assert nixpkgs.lib.all (
              b:
              let
                msgs = failed (visitHost (builtins.elemAt b 0));
              in
              builtins.length msgs == 1 && nixpkgs.lib.hasInfix (builtins.elemAt b 1) (builtins.head msgs)
            ) visitBad;
            assert !visitStore.success;
            assert (visitCommands { lock = "allow"; suspend = "ask"; }).LoadCredential == [ "p620:/run/agenix/nixi-visit-key" "p620.command:/run/agenix/command-key" ];
            assert nixpkgs.lib.hasSuffix " --commands 'p620=lock:allow,suspend:ask'" (visitCommands { lock = "allow"; suspend = "ask"; }).ExecStart;
            assert (visitCommands { }).LoadCredential == visitGood.config.systemd.services.nixi-visit.serviceConfig.LoadCredential;
            assert (visitCommands { }).ExecStart == visitGood.config.systemd.services.nixi-visit.serviceConfig.ExecStart;
            assert !(nixpkgs.lib.any (r: r.success) visitWaived);
            pkgs.writeText "nixi-visit.service" visitGood.config.systemd.units."nixi-visit.service".text;

          # the wrapper's PATH carries what the plugin sandbox needs (#190); reads the recipe, so it doesn't build the package
          wrapper-has-sandbox-tools =
            assert nixpkgs.lib.all (
              p: nixpkgs.lib.hasInfix (builtins.unsafeDiscardStringContext (nixpkgs.lib.makeBinPath [ p ])) self.packages.${system}.nixi-companion.postFixup
            ) [ pkgs.bubblewrap pkgs.passt pkgs.iproute2 pkgs.hypridle ];
            pkgs.runCommand "wrapper-has-sandbox-tools" { } "touch $out";
        }
        // nixpkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isx86_64 {
          visit-door = import ./tests/visit_vm.nix {
            inherit pkgs;
            module = self.nixosModules.visit;
            package = self.packages.${system}.nixi-visit;
          };
        }
      );

      formatter = forSystems (system: nixpkgs.legacyPackages.${system}.nixpkgs-fmt);
    };
}
