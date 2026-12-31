self:
{ config, lib, pkgs, ... }:
let
  cfg = config.services.nixi-visit;
  tailnetIp = import ./tailnet-ip.nix lib;
  names = map (c: c.name) cfg.callers;
  # what a caller may ask this machine to do (#298): only the commands that are set
  listed = c: lib.filterAttrs (_: v: v != null) c.commands;
  commanders = lib.filter (c: listed c != { }) cfg.callers;
  keyFiles = map (c: toString c.keyFile) cfg.callers ++ map (c: toString c.commandKeyFile) (lib.filter (c: c.commandKeyFile != null) cfg.callers);
  command = policies: what: lib.mkOption {
    type = lib.types.nullOr (lib.types.enum policies);
    default = null;
    description = "May this machine ask Nixi here to ${what}? Unset: no. `ask`: after a click here."
      + lib.optionalString (lib.elem "allow" policies) " `allow`: without one, also while the screen is locked.";
  };
in
{
  options.services.nixi-visit = {
    enable = lib.mkEnableOption "the door through which another machine's Nixi may visit this one, on the tailnet";
    address = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "This host's tailnet IPv4 address to bind (100.64.0.0/10).";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 9189;
      description = "TCP port; opened on the tailscale interface only.";
    };
    user = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "The desktop user whose Nixi answers.";
    };
    callers = lib.mkOption {
      type = lib.types.listOf (
        lib.types.submodule {
          options = {
            name = lib.mkOption {
              type = lib.types.strMatching "[a-z0-9][a-z0-9-]{0,31}";
              description = "The name Nixi shows for this machine.";
            };
            address = lib.mkOption {
              type = lib.types.str;
              description = "Its tailnet IPv4 address.";
            };
            keyFile = lib.mkOption {
              type = lib.types.pathWith { inStore = false; absolute = true; };      # a store path is world-readable
              description = "Runtime path of the key this pair of machines shares (an agenix path), read through LoadCredential; never a store path.";
            };
            commands = {
              lock = command [ "ask" "allow" ] "lock the screen";
              pause = command [ "ask" "allow" ] "pause what is playing";
              restart-nixi = command [ "ask" ] "restart itself";
              suspend = command [ "ask" ] "put this computer to sleep";
            };
            commandKeyFile = lib.mkOption {
              type = lib.types.nullOr (lib.types.pathWith { inStore = false; absolute = true; });
              default = null;
              description = "Runtime path of a second key for `commands`, so that the key for questions can't start anything. Never a store path.";
            };
          };
        }
      );
      default = [ ];
      description = "The machines that may visit, each with a key of its own.";
    };
    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.nixi-visit;
      description = "Package providing bin/nixi-visit.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = config.services.tailscale.enable;
        message = "services.nixi-visit requires services.tailscale.enable";
      }
      {
        assertion = cfg.address != null && tailnetIp cfg.address;
        message = "services.nixi-visit.address must be IPv4 in 100.64.0.0/10 and not 100.100.100.100";
      }
      {
        assertion = cfg.user != null && cfg.user != "root" && config.users.users ? ${toString cfg.user};
        message = "services.nixi-visit.user must be a user of this host, not root";
      }
      {
        assertion = cfg.callers != [ ];
        message = "services.nixi-visit.callers must not be empty";
      }
      {
        assertion = builtins.all (c: tailnetIp c.address) cfg.callers;
        message = "services.nixi-visit.callers addresses must be IPv4 in 100.64.0.0/10 and not 100.100.100.100";
      }
      {
        assertion = lib.allUnique names && lib.allUnique (map (c: c.address) cfg.callers) && lib.allUnique keyFiles;
        message = "services.nixi-visit.callers must each have a name, an address and a key of their own";
      }
      {
        assertion = builtins.all (c: c.commandKeyFile != null) commanders;
        message = "services.nixi-visit.callers with commands need a commandKeyFile";
      }
    ];

    users.users.nixi-visit = {
      isSystemUser = true;
      group = "nixi-visit";
    };
    users.groups.nixi-visit = { };

    # the desktop's Nixi makes its socket here; setgid, so the socket gets the door's group and nobody else can reach it
    systemd.tmpfiles.rules = [
      "d /run/nixi-visit 2750 ${toString cfg.user} nixi-visit -"
      "f+ /run/nixi-visit/callers 0640 ${toString cfg.user} nixi-visit - ${lib.concatStringsSep "," names}"      # Settings shows a switch for each
    ];

    systemd.services.nixi-visit = {
      wantedBy = [ "multi-user.target" ];
      after = [ "tailscaled.service" ];
      wants = [ "tailscaled.service" ];
      serviceConfig = {
        ExecStart = "${cfg.package}/bin/nixi-visit --address ${lib.escapeShellArg (toString cfg.address)} --port ${toString cfg.port} --user ${lib.escapeShellArg (toString cfg.user)}"
          + lib.concatMapStrings (c: " --caller ${lib.escapeShellArg "${c.name}=${c.address}"}") cfg.callers
          + lib.concatMapStrings (c: " --commands ${lib.escapeShellArg "${c.name}=${lib.concatStringsSep "," (lib.mapAttrsToList (k: v: "${k}:${v}") (listed c))}"}") commanders;
        LoadCredential = map (c: "${c.name}:${toString c.keyFile}") cfg.callers
          ++ map (c: "${c.name}.command:${toString c.commandKeyFile}") commanders;
        User = "nixi-visit";
        Group = "nixi-visit";
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateTmp = true;
        PrivateDevices = true;
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
        RestrictAddressFamilies = [ "AF_INET" "AF_UNIX" ];
        MemoryMax = "64M";
        Restart = "always";
        RestartSec = 5;
      };
    };

    networking.firewall.interfaces.${config.services.tailscale.interfaceName}.allowedTCPPorts = [ cfg.port ];
  };
}
