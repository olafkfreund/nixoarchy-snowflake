# nixi-visit alone (#291): the door for visits, without the companion.
{
  lib,
  stdenvNoCC,
  makeWrapper,
  python3,
}:
stdenvNoCC.mkDerivation {
  pname = "nixi-visit";
  version = "0.1.0";
  src = lib.fileset.toSource {
    root = ../app;
    fileset = lib.fileset.unions [ ../app/visit_serve.py ../app/visit_wire.py ];
  };
  nativeBuildInputs = [ makeWrapper ];
  installPhase = ''
    mkdir -p $out/share/nixi-visit $out/bin
    cp visit_serve.py visit_wire.py $out/share/nixi-visit/
    makeWrapper ${python3}/bin/python3 $out/bin/nixi-visit --add-flags $out/share/nixi-visit/visit_serve.py
  '';
  meta.mainProgram = "nixi-visit";
}
