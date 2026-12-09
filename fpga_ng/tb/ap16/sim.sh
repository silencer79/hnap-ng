#!/usr/bin/env bash
# sim.sh - ein Lauf von tb_ap16:  sim.sh <v|i> <szenario> <strobe-modus> <lauf-name> [plusargs...]
#   v = Verilator-Kompilat (build/vobj/tb_ap16_v), i = iverilog-Kompilat (build/tb.vvp)
# Solldateien <szenario>.{a,b,c,d,pa}.hex koennen ueber A= B= C= D= PA= (Umgebung) ersetzt
# werden, das Verilator-Kompilat ueber BIN=. Laeuft in rtl/rom (ROM-Vorgaben von hnap_symtab). Exit-Code = der des Simulators.
set -u
here=$(cd "$(dirname "$0")" && pwd)
fpga=$(cd "$here/../.." && pwd)
B=$here/build
sim=$1; s=$2; m=$3; name=$4
shift 4
meta() { sed -n "s/^$1=//p" "$B/$s.meta"; }
fa=${A:-$B/$s.a.hex}; fb=${B_:-$B/$s.b.hex}; fc=${C:-$B/$s.c.hex}; fd=${D:-$B/$s.d.hex}; fpa=${PA:-$B/$s.pa.hex}
lines() { grep -c '' "$1"; }
args=("+prog=$B/$s.prog.hex" "+nprog=$(lines "$B/$s.prog.hex")" "+plan=$B/$s.plan.hex"
      "+nsamp=$(meta NSAMP)" "+pa_n0=$(meta PA_N0)" "+pa_n1=$(meta PA_N1)"
      "+sa_exp=$fa" "+sa_n=$(lines "$fa")" "+sb_exp=$fb" "+sb_n=$(lines "$fb")"
      "+sc_exp=$fc" "+sc_n=$(lines "$fc")" "+sd_exp=$fd" "+sd_n=$(lines "$fd")"
      "+pa_exp=$fpa" "+pa_n=$(lines "$fpa")"
      "+sa_rpt=$B/$name.sa.rpt" "+sb_rpt=$B/$name.sb.rpt" "+sc_rpt=$B/$name.sc.rpt"
      "+sd_rpt=$B/$name.sd.rpt" "+pa_rpt=$B/$name.pa.rpt"
      "+hnap_strobe_mode=$m" "+tb_rpt=$B/$name.tb.rpt" "+out_file=$B/$name.out" "$@")
rm -f "$B/$name".{sa,sb,sc,sd,pa,tb}.rpt "$B/$name.out"
cd "$fpga/rtl/rom" || exit 99
ulimit -c 0
if [ "$sim" = v ]; then
    "${BIN:-$B/vobj/tb_ap16_v}" "${args[@]}"
else
    vvp -n "$B/tb.vvp" "${args[@]}"
fi
