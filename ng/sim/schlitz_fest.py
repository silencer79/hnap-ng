#!/usr/bin/env python3
"""schlitz_fest.py – bitgenaues Festkommamodell von Sender und Empfänger des HNAP-NG-Datenschlitzes.

Verbindliche Vorgabe für das RTL (ng/rtl/ng_*.v): jede hier benannte Größe muss Bit für Bit gleich herauskommen.
Gegliedert wie ng/fpga/schlitz_architektur.md §2 (R1–R8, D1, E1–E3) und §4 (Sender). Gerechnet wird nur mit ganzen
Zahlen (numpy int64, über alle Blöcke eines Stapels zugleich); Gleitkomma kommt nur beim Erzeugen der Tabellen und
in der Selbstprüfung vor. Festgelegte Wortbreiten und Schalter: Klasse Param (FEST) und die Konstanten unten;
Begründung durch Messung: ng/sim/schlitz_fest_messung.py → ergebnis/schlitz_fest.txt.

Aufrufe:
  python3 schlitz_fest.py --selbsttest     Prüfungen 1–6 (siehe selbsttest()), Ausgabe auf stdout, Exit 0 nur bei Erfolg
  python3 schlitz_fest.py --tabelle        festgelegte Konstanten und Tabellen im Klartext

================================================================================================== Bezeichnungen
  rshr(v, n) = (v + 2^(n−1)) >> n für n ≥ 1, v für n = 0      (>> arithmetisch; Rundung halb aufwärts)
  sat_W(v)   = min(max(v, −2^(W−1)), 2^(W−1) − 1)             usat_W(v) = min(v, 2^W − 1) für v ≥ 0
  wrap_W(v)  = Zweierkomplement-Umlauf auf W bit              bl(v) = Zahl der Bits von v ≥ 0 (bl(0) = 0)
  mant24(re, im): sh = max(0, bl(|re| ODER |im|) − 23); Ergebnis (re >> sh, im >> sh)   (gemeinsame Schiebung, s24)
  Komplexe Produkte immer exakt (volle Breite), danach eine einzige Rundung:
      a·b      = (ar·br − ai·bi, ar·bi + ai·br)          a·conj(b) = (ar·br + ai·bi, ai·br − ar·bi)
  vek(x, y)    = hnap_cordic Vektormodus  → Phase s18 (2^18 = 2π, +π erscheint als −2^17), Betrag „mag" u25
  rot(x, y, w) = hnap_cordic Rotationsmodus → (x + jy)·e^{jw}, s25                 (fpga/model/hnap_fxp/cordic.py)
  divu(n, d)   = hnap_divu mit FRAC = 17: ⌊n·2^17 / d⌋, gesättigt auf 2^24 − 1     (fpga/model/hnap_fxp/divu.py)
  Träger k = −22 … −1, +1 … +22 (44, Index i = 0 … 43 aufsteigend), FFT-Platz k mod 64; gerade Träger g_j
  (j = 0 … 21), ungerade (22); Piloten k = −17, −6, +6, +17 (i = 5, 16, 27, 38); 40 Datenträger je Symbol.
  Schlitz: Symbol 0 Referenz, Symbole 1 … 13 Daten; Datensymbol-Index m = 0 … 12 (= Symbol m + 1).
  Zelle j = 40·m + (Lage des Datenträgers unter den 40, aufsteigende Frequenz), j = 0 … 519.

================================================================================================== Empfänger
Eingang: Abtaststrom s16 I/Q bei 256 kS/s (hnap_rx_ringbuf), Abtastnummer n0 des Schlitzbeginns (erster Wert der
Schutzzeit des Referenzsymbols), Modulation Qm, Kontext (Vorwissen), Schalter (mitteln, sh_max, gerade, komplex).

E0  Fenster laden (hnap_rx_load unverändert; job_norm = 1, job_mix_en = 1, job_from_en = 0, job_theta = 0,
    job_nref = n0): Fenster des Symbols s = 0 … 13: job_end = n0 + 68·s + 65 (64 Werte, um RUECK = 2 in die Schutzzeit
    vorgezogen). e_s = max(0, 14 − bl(ODER über |i|, |q| der 64 Rohwerte)); x = roh << e_s;
    θ(t) = wrap32(Δθ·(t − n0)); y = nco.mix_down(x, θ(t)) (s16); mit job_fft = 1: X_s = hnap_fft64(y) (s24).
R1  Rohfenster des Referenzsymbols: wie E0 mit job_fft = 0 und Δθ = ktx.dtheta (Vorwissen, 0 = keins) → r[0 … 63].
R2  Hälftenkorrelation c = Σ_{n=0…31} r[n+32]·conj(r[n])   (exakt, s38 je Komponente; Ergebnisfelder kor_r, kor_i).
R3  cm = mant24(c);  p_c = vek(cm).phase.
    Anfangsschlitz (ktx.n = 0):  Δθ = wrap32(ktx.dtheta + (p_c << 9))      (eindeutig bis ±4000 Hz um das Vorwissen)
    sonst:                        Δθ = ktx.dtheta
    Grobaufsicht (nur ktx.n > 0):  cf' = cf + rshr(cm − cf, min(SHTAB[ktx.n − 1], sh_max))  (je Komponente, s24)
        verloren = |vek(cf').phase| > GROB_SCHWELLE (61 681 = 2^18·4/17, entspricht 1882 Hz)
    Anfangsschlitz: cf' = 0, verloren = 0.
R4  Referenzsymbol wie E0 mit Δθ → X_0, e_ref = e_0.   Y0[i] = sat_WY(rshr(X_0[k_i mod 64], SH_Y)) je Träger.
R5  Hg_j = (rshr(a·Yr + b·Yi, 1), rshr(a·Yi − b·Yr, 1)) mit REF_j = a + jb, a, b = ±1  (nur Vorzeichen und Addition)
    PG = Σ_gerade |Y0|²,  PU = Σ_ungerade |Y0|²   (exakt, u40)
    Wertebereich (WY = 18): Hg_j, hg_j (K) und zp_m (D1) liegen in −2^17 … +2^17, also in s19, nicht in s18 –
    +2^17 entsteht z. B. mit Y0 = (−2^17, 2^17 − 1) und REF = −1 + j. Das Modell rechnet sie ungesättigt, das RTL
    ebenso mit s19 (ng_ref_est.v, ng_eq.v). Begrenzt wird nur beim Schreiben in den Kontext: hg' = sat_WY(hg)
    (siehe „Kontext aus"), wie kout_hg in ng_ref_est.v.
R6  ct = Σ über die 20 Paare benachbarter gerader Träger gleichen Vorzeichens  Hg_{j+1}·conj(Hg_j);
    p_t = vek(mant24(ct)).phase;  Zeitlage in 1/8 Abtastwert: tau8 = −rshr(p_t, 10) − 16   (positiv = später)
K   Kontextfilter. sh = min(SHTAB[ktx.n], sh_max)   (Gewicht 2^−sh; SHTAB = 0, 1, 2, 2, 2, 3, 3, …)
    mitteln = 1 und ktx.n > 0:
        de = e_ref − ktx.e;  hgA = sat_WY(ktx.hg << de) bzw. rshr(ktx.hg, −de);
                              nnA = usat_40(ktx.nn << 2de) bzw. rshr(ktx.nn, −2de)
        p_d = vek(mant24(Σ_j Hg_j·conj(hgA_j))).phase;  dr = rot(65536, 0, p_d)      (Einheitszeiger, F = 16)
        hgR = sat_WY(rshr(hgA·dr, 16));   hg = hgR + rshr(Hg − hgR, sh);   nn = nnA + rshr(PU − nnA, sh)
    sonst: hg = Hg, nn = PU.
R7  PH = Σ_j |hg_j|² (u40);  shm = max(0, bl(PH ODER nn) − 24);  mh = PH >> shm;  mn = nn >> shm
    vn = (VT[sh_max][ktx.n]·mn) >> 9   (VT = round(256·v), v = Rauschanteil der gemittelten Schätzung nach diesem
                                         Schlitz; mit mitteln = 0 gilt die Zeile sh_max = 0, also VT = 256)
    wahl = Zahl der i ∈ {0, 1, 2} mit (mh << 7) ≥ CW_i·vn,  CW = (771, 4185, 25728) = round(256·(10^{0,4; 1,2; 2,0} + ½))
R8  Kanalfilter H = D_t·V·D_g^H·hg mit den 64. Einheitswurzeln w[n] = (cos, sin)(2πn/64) in s18.16 (wie twiddle64):
        Hg'_j = sat_WY(rshr(hg_j·w[(3·g_j) mod 64], 16))
        H'_i  = sat_WY(rshr(Σ_j V[wahl][i][j]·Hg'_j, F_V))        V reell, s(W_V) mit F_V Bruchbits (FEST: s12, 11),
                                                                   V[43−i][21−j] = V[i][j] (nur i = 0 … 21 im ROM)
        H_i   = sat_WY(rshr(H'_i·conj(w[(3·k_i) mod 64]), 16))
    gk_i = Hr² + Hi²;  nh = bl(ODER über |Hr_i|, |Hi_i| aller 44 Träger);  SZ = max(0, 2·nh − N_Z)
    gs_i = rshr(gk_i, SZ − F_G) (bzw. gk_i << (F_G − SZ), wenn SZ < F_G)        (|H|² in Zelleinheiten, F_G Bruchbits)
D1  Datensymbol m (Symbol s = m + 1): d = SH_Y + e_s − e_ref;  Y[i] = sat_WY(rshr(X_s, d)) bzw. sat_WY(X_s << −d)
    z[m][i] = sat_WZ(rshr(Y[i]·conj(H_i), SZ)) für alle 44 Träger; die 40 Datenträger in den Zellpuffer (Zelle j),
    Pilotsumme zp_m = rshr(Σ_p PIL[m][p]·z[m][i_p], 2)   (PIL = ±1; s(WZ))
E1  Skala der Softwerte (eine Division je Schlitz):
        NNc = max(nn, PH >> CAP, 1);  nb = bl(NNc);  mu = NNc auf 24 bit normiert (>> (nb−24) bzw. << (24−nb))
        s_m = divu(KC[Qm], mu);  SHL = min(max(17 + KE[Qm] + (nb − 24) + F_G − SZ, 0), 47)
    Phasengerade über die 13 Pilotsummen:
        a0 = vek(mant24(Σ_{m=1…12} zp_m·conj(zp_{m−1}))).phase
        b0 = vek(mant24(Σ_m rot(zp_m, wrap18(−a0·m)))).phase
        (θ_m, w_m) = vek(zp_m);   r_m = wrap18(θ_m − b0 − a0·m)
        ungewichtet (festgelegt; C182 = 5761 = round(2^20/182), C13 = 5041 = round(2^16/13)):
                                   Δa = rshr(C182·Σ_m (m − 6)·r_m, 20);  Δb = rshr(C13·Σ_m r_m, 16) − 6·Δa
        a = wrap18(a0 + Δa),  b = wrap18(b0 + Δb)
        gerade = 1: φ_m = wrap18(b + a·m);   gerade = 0: φ_m = vek(Σ_m zp_m).phase für alle m
        c_m = rot(65536, 0, wrap18(−φ_m))          (Dreher e^{−jφ_m}, 2 × s18 mit F = 16)
    Komplexe Gerade durch die gedrehten Pilotsummen (immer gerechnet; zwei Divisionen je Schlitz):
        PD = Σ_p gs[i_p] (4 Piloten, < 2^19);  nd = bl(max(PD, 1));  mD = PD << (24 − nd)
        R13 = min(divu(N13, mD), 2^17 − 1),  R182 = min(divu(N182, mD), 2^17 − 1)
                                              (N13 = round(2^26/13), N182 = round(2^30/182); die Grenze greift nur bei PD = 0)
        zr_m = sat_WZ(rshr(zp_m·c_m, 16));  S0 = Σ_m zr_m;  S1 = Σ_m (m − 6)·zr_m
        g0 = sat_18(rshr(S0·R13, nd + 1 − F_G));  g1 = sat_18(rshr(S1·R182, nd + 5 − F_G))      (F = 16; 1,0 = 65536)
        u_m = sat_18(g0 + (m − 6)·g1)
    komplex = 1 (Vorgabe; gleicht Betrag und Phase aus):
        d_m = sat_18(rshr(c_m·conj(u_m), 16));  γ_m = usat_18(rshr(|u_m|², 16))
    komplex = 0 (nur die Phase der komplexen Geraden, Betrag bleibt 1):
        p_u,m = vek(u_m).phase;  d_m = rot(65536, 0, wrap18(−(φ_m + p_u,m)));  γ_m = 65536
        (die ungewichtete Phasengerade allein kostet bei kleinem Rauschabstand rund 0,1 dB – Messung Teil B, „p_roh")
    Γ_m = rshr(γ_m·AQ[Qm], 16)                     (AQ = round(2^16·A), A = halber Pegelabstand der Achse)
    Kontext aus: n' = 0 und dtheta' = 0, wenn verloren; sonst n' = min(ktx.n + 1, 15),
                 dtheta' = wrap32(Δθ + rshr(a·KF68, 10 + sh));   e' = e_ref, hg' = sat_WY(hg), nn' = nn, cf' wie R3.
                 (hg' = sat_WY(hg): der Kontext hält s(WY); einziger betroffener Wert ist hg = +2^17 → 2^17 − 1,
                 gleich kout_hg in ng_ref_est.v. Bis 2026-11-27 legte das Modell hg ungesättigt ab und die
                 Kontextdatei lief auf 18 bit um, aus +2^17 wurde −2^17 – Befund ng/tb/gp_schlitz.)
E2  je Zelle j (Symbol m, Träger i):
        (x, y) = sat_WZ(rshr(z[j]·d_m, 16));   G = usat_(WZ−1)(rshr(gs_i·Γ_m, 16))    (u17; G hat F_G Bruchbits gegen x)
        je Achse v ∈ {x, y}, vf = v << F_G, L = 2^(Qm/2) Pegel:
            harter Index  h = Zahl der t ∈ {−(L/2−1), …, L/2−1} mit vf > 2·t·G                   (0 … L−1)
            Bit κ der Achse:  T = TA[Qm][h][κ]·vf + 2·TB[Qm][h][κ]·G                             (passt in s25)
            Softwert          q = max(−31, min(31, rshr(T·s_m, SHL)))                             (positiv = Bit 0)
    Bit i der Zelle: i gerade → Achse x, κ = i/2;  i ungerade → Achse y, κ = (i − 1)/2   (wie qam.py)
    Herleitung: Max-Log-Softwert λ = (A/n0)·(α·x + β·G) mit α = 4·TA, β = 8·TB (schlitz_architektur.md §2),
    q = sat(S·λ) mit S = ldpc_fest.SKALA6·SKALA_FAKTOR (QPSK 5,657, 16QAM 4, 64QAM und 256QAM 4·2^−0,5 = 2,83; Faktor
    nach Messung Teil S); KC = round(88·S·A·2^KE) mit 2^22 ≤ KC < 2^23, n0 = nn/22.
E3  Softwert von Bit i der Zelle j: Strombit sb_idx = i·520 + j des Decoders (Reihenfolge e, ldpc_fest Kopf (1));
    Pufferadresse = {i[2:0], j[9:0]} = i·1024 + j  (PUFFER_ADRESSE; Leseseite: mitlaufende Zähler i, j).

Wertebereiche mit dem Satz FEST (für die Registerbreiten im RTL; alle Summen exakt):
    c: s38 je Komponente;  ct, Σ Hg·conj(hgA): s42;  PG, PU, PH: u40;  Σ V·Hg': s35;  Y·conj(H): s37;  gk: u36;
    Σ der 4 Piloten: s20;  Σ zp_m·conj(zp_{m−1}): s41;  Σ rot(zp): s23;  Σ r_m: s22;  Σ (m−6)·r_m: s24;
    S0: s22, S1: s24;  S0·R13, S1·R182: s41;  z·d: s37;  gs·Γ: u35;  T: s25;  T·s_m: s42;  SHL 0 … 47;
    s_m, R13, R182: u17;  mu ∈ [2^23, 2^24);  SZ 0 … 22;  nd 1 … 19.

================================================================================================== Form 1 (Steuerbereich)
Form = Zahl und Lage der Blocksymbole um das Referenzsymbol (FORMEN, Tafel ng/rtl/rom/schlitz_form.hex): Form 0 = der
Datenschlitz oben (13 Symbole bei +1 … +13, Pilotzeile m; alles oben gilt unverändert und bitgleich), Form 1 = Steuer-
bereich (ng/fpga/einbau_plan_c.md §2.1 Nr. 5, Naht ng/fpga/c1_naht.md §4): das Referenzsymbol ist die Steuerreferenz
SREF (DL 2), n0 = erster Wert ihrer Schutzzeit; die Steuerelemente SE0, SE1, SE2 (DL 0, 1, 3) liegen bei d_s = −2, −1, +1
Symbolen (F1_LAGE), Pilotzeile PIL[s] (F1_ZEILE), immer QPSK (Qm = 2, Stufe 0). Gleitkomma-Vorbild: ng/sim/steuer.py
„Neue Lage“ (empfang_c, pilotsummen_c, steigung_c, korrektur_c; gemessen in ergebnis/steuer_c.txt).
Auftrag: maske = job_maske[2:0] (Bit s = 1: SE s gehört; K0 111, KU 011, KT 100; maske 0 ist kein Auftrag → job_err
wie Stufe 15); vorw = job_vorw = (ktx.n ≥ 1) wählt den Zweig: 1 „wiener“ (Ablage bekannt), 0 „dreh“ (ohne Vorwissen);
Schalter wie der UE-Kontext der Naht §6.1: mitteln = 0, sh_max = 2 (gerade, komplex ohne Bedeutung).
F0  R1–R8 und K wie oben, aber nur mit dem Fenster der SREF (e_ref = e_0, X_0): Hg, H, gs, nn, PH, SZ, Δθ, sh, verloren.
F1  (D1) je SE s = 0, 1, 2: Fenster wie E0 mit job_end = n0 + 68·d_s + 65 (gemischt mit Δθ, Phasenbezug n0) → e_s, X_s;
    Y_s,i = sat_WY(schieb(X_s[k_i mod 64], SH_Y + e_s − e_ref));  z_s,i = sat_WZ(rshr(Y_s,i·conj(H_i), SZ)) (44 Träger);
    Zelle j = 40·s + Lage (j = 0 … 119, 40 Datenträger aufsteigend);  zp_s = rshr(Σ_p PIL[s][p]·z_s,i_p, 2)  (s19).
    Das RTL lädt nur die gehörten SE (Naht §4); Werte nicht gehörter SE sind unbestimmt und gehen nirgends ein.
F2  (E1) Konstanten je maske (f1_tafel, schlitz_form.hex): N = Zahl der gehörten SE; D6_s = 6·d_s − 6·Mittel der gehörten
    d (ganzzahlig, nicht gehörte s: 0) – K0 (−8, −2, +10), KU (−3, +3, 0), KT (0, 0, 0); Q2 = Σ D6_s²  (K0 168, KU 18);
    DQ_s = round(2^16·D6_s/6) (s18); Paare der Steigung p01 = SE0 und SE1 gehört, p1R = SE1 gehört, pR2 = SE2 gehört;
    A0 = round(5632·τ0·N), A1 = round(5632·τ1·Q2/36) (5632 = 256·22); K0 = 23 − c0, CN0 = round(5632·τ0·2^c0),
    K1 = 23 − c1, CN1 = round(90112·τ1/36·2^c1), c so gewählt, dass 2^22 ≤ CN < 2^23 (τ0 = 0,15, τ1 = 0,03: K0 = 10,
    CN0 = 6 920 602, K1 = 7, CN1 = 4 921 317; A0 = 845/1690/2534 für N = 1/2/3, A1 = 788 (K0), 84 (KU), 0 (ein SE)).
    Rechenfolge (vorw je Auftrag; alle Produkte exakt, eine Rundung je Zeile):
    1 Skala wie E1 mit Qm = 2: NNc, nb, mu, s_m = divu(KC[2], mu), SHL = min(max(17 + KE[2] + (nb − 24) + F_G − SZ, 0),
      47)                                                                                               Division 1
    2 PD = Σ_p gs[i_p] (u19);  nd = bl(max(PD, 1)) (nur Auskunft)
    3 Steigung: AS = p01·16·zp_1·conj(zp_0) + p1R·PD·conj(zp_1) + pR2·PD·zp_2 (s41);  a = vek(mant24(AS)).phase (s18;
      AS = 0 → a = 0). Die SREF ist Stützstelle mit dem Wert 1 ≙ PD/16 in zp-Einheiten (steuer.steigung_c mal PD²/16).
    4 φ_s = vorw ? 0 : wrap18(rshr(a·DQ_s, 16));  c_s = (nicht gehört) 0 | (vorw) (65536, 0) | (sonst) rot(65536, 0,
      wrap18(−φ_s))  (CORDIC, F = 16)
    5 zr_s = sat_WZ(rshr(zp_s·c_s, 16));  S0 = Σ_s zr_s (s20);  S1 = Σ_s D6_s·zr_s (s23)
    6 X0 = 16·S0 − vorw·N·PD (nur der Realteil bekommt −N·PD; s24);  X1 = vorw ? S1 : 0
    7 NQ22 = usat_29(schieb(nn, SZ − 2)) (= 22 × Rauschleistung je Zelle in gs-Einheiten)
      DEN0 = max(A0·PD + vorw·(NQ22 << 8), 2^(K0 − 1)),  DEN1 = max(A1·PD + vorw·(NQ22 << 8), 2^(K1 − 1))   (u38)
      nb_k = bl(DEN_k);  mD_k = DEN_k >> (nb_k − 24) (abschneidend) bzw. DEN_k << (24 − nb_k)   (∈ [2^23, 2^24))
      R0 = divu(CN0, mD0) (Division 2),  R1 = divu(CN1, mD1) (Division 3)                         (beide u17)
    8 G0 = sat_18(rshr(X0·R0, nb0 − K0)),  G1 = sat_18(rshr(X1·R1, nb1 − K1))   (F = 16; Schiebung 0 … 31; s41/s40)
    9 u_s = (nicht gehört) 0 | (vorw) sat_18(65536 + G0 + D6_s·G1) | (sonst) G0
      d_s = sat_18(rshr(c_s·conj(u_s), 16));  γ_s = usat_18(rshr(|u_s|², 16));  Γ_s = rshr(γ_s·AQ[2], 16)
    Herleitung (Gleitkomma korrektur_c, „wiener“: g_s = 1 + w0·(g0 − 1) + w1·g1·Δ_s, w0 = τ0/(τ0 + v/N), w1 = τ1/(τ1 +
    v/S2), v = n0/P): gekürzt w0·(g0 − 1) = τ0·(Σ zp_roh − N·P)/(τ0·N·P + n0) und w1·g1·Δ_s = τ1·(Σ zp_roh·Δ)·Δ_s/(τ1·S2·P
    + n0) – Gewicht und Normierung in je EINER Division. Festkomma: P = PD·2^(SZ−2), zp_roh = zp·2^(SZ+2), n0 = nn/22,
    Δ = D6/6, S2 = Q2/36. „dreh“ (g_s = e^{jφ_s}·Mittel(zp_k·e^{−jφ_k})/P) ist dieselbe Rechnung ohne Rauschterm,
    ohne „1 +“ und mit gedrehten Pilotsummen. Der Schätzer braucht also wie Form 0 drei Divisionen je Auftrag.
F3  (E2) wie E2 mit Qm = 2 für die Zellen j = 0 … 119 (Datensymbol m = j div 40 = s, Träger i = Lage): (x, y), G, h,
    T = x << 2 bzw. y << 2 (TA = 1, TB = 0), q = max(−31, min(31, rshr(T·s_m, SHL))). Ausgabe: Softwert e = 2j + i
    (i = 0 Achse x, 1 Achse y) ist Sendebit e der Folge SE0, SE1, SE2 (SE s: e = 80·s … 80·s + 79; Pufferadresse
    {i[2:0], j[9:0]} wie E3). Nicht gehörte SE: d_s = 0, also q = 0 (das RTL darf dort Beliebiges liefern).
    Der Steuerwort-Empfang (Ringsumme, Softbits u8, Viterbi, CRC, Annahme) steht in ng/sim/steuer_fest.py.
F4  Kontext aus wie oben mit der Steigung a aus F2 (statt der Phasengerade): n' = verloren ? 0 : min(n + 1, 15),
    dtheta' = verloren ? 0 : wrap32(Δθ + rshr(a·KF68, 10 + sh)); e' = e_ref, hg' = sat_WY(hg), nn' = nn, cf'.
Wertebereiche Form 1: zp s19; 16·zp·conj(zp) s40; PD·zp s37; AS s41; a·DQ s35; zr s18; S0 s20; S1 s23; X0 s24;
    X1 s23; A0·PD u31; DEN u38 (nb ≤ 38); X0·R0 s41, X1·R1 s40; D6·G1 s22; u, c, d s18; γ u18; Γ u17.
Gegenüber Form 0 ändern sich nur Zahl, Lage und Pilotzeilen der Fenster (F1) und der Schätzer (F2); F0, F3, F4 sind
die Rechenwerke von Form 0 mit anderen Eingängen (gleiches s_m/SHL wie Qm 2, gleiche Demapper-Tafeln).

================================================================================================== Formen 2 und 3 (Systemblock, Anfrage)
Meilenstein C3 (ng/fpga/c3_naht.md §2.2, §2.3, §4.2, §4.3; einbau_plan_c.md §5.3 C3.3). Form 2 = Systemblock (BS → UE,
DL-SF0: Referenz in Symbol 49, N = 9 Blocksymbole in 50 … 58), Form 3 = Anfrage des RA-Bursts (UE → BS, UL-SF0: Referenz
in 53, N = 4 Blocksymbole in 54 … 57). Beide sind „die ersten N Datensymbole eines Datenschlitzes“: n0 = erster Wert der
Schutzzeit des Referenzsymbols, Blocksymbol n = 0 … N − 1 bei d_n = n + 1 Symbolen (FORMEN), Pilotzeile PIL[n], immer
QPSK (Qm 2, Stufe 0), alle N Symbole gehört (keine Maske). Gleitkomma-Vorbild: ng/sim/steuer.py empfang_geschaetzt und
_korrektur (gemessen in ergebnis/steuer.txt, Zeilen SB und RA); Messung Festkomma gegen Gleitkomma: steuer_messung.py
c3bler → ergebnis/steuer_c3.txt.
Auftrag: form = job_form (2, 3); vorw = job_vorw wählt den Zweig wie bei Form 1: 1 „wiener“ (Ablage bekannt: UE-Kontext
mit n ≥ 1; an der BS das Vorwissen „Ablage 0“ = Kontext n = 1, dtheta = 0, cf = 0, kontext_vorw0), 0 „dreh“ (Kontext
n = 0, Δθ aus den Hälften der Referenz). Schalter mitteln = 0, sh_max = 2 (gerade, komplex ohne Bedeutung).
G0  wie F0: R1–R8 und K nur mit dem Fenster des Referenzsymbols → e_ref, H, gs, nn, PH, SZ, Δθ, sh, verloren.
G1  (D1) je Blocksymbol n: Fenster wie E0 mit job_end = n0 + 68·(n + 1) + 65 (gemischt mit Δθ, Phasenbezug n0) → e_n, X_n;
    Y_n,i und z_n,i (44 Träger) wie F1;  Zelle j = 40·n + Lage (j = 0 … 40·N − 1);  zp_n = rshr(Σ_p PIL[n][p]·z_n,i_p, 2)
    (s19).
G2  (E1) Konstanten je Form (fb_tafel; schlitz_form.hex Worte 16·f + 10 … 16·f + 15): D2_n = 2n − (N − 1) (= 2·Δ_n mit
    Δ_n = n − (N − 1)/2, Lage minus Schwerpunkt) und D6_n = 3·D2_n – Form 2: D2 = −8, −6, … , +8, D6 = −24, −18, … , +24;
    Form 3: D2 = −3, −1, +1, +3, D6 = −9, −3, +3, +9;  Q2 = Σ D6_n² (2160, 180);  A0 = round(5632·τ0·N) (7603, 3379),
    A1 = round(5632·τ1·Q2/36) (10138, 845);  K0/CN0 und K1/CN1 wie Form 1 (10/6 920 602, 7/4 921 317; τ0 0,15, τ1 0,03).
    Rechenfolge wie F2 mit N gehörten Symbolen; was von F2 abweicht, trägt einen Stern:
    1  Skala wie F2-1 (Qm 2): NNc, nb, mu, s_m, SHL                                                       Division 1
    2  PD = Σ_p gs[i_p] (u19);  nd = bl(max(PD, 1))
    3* Steigung: AS = PD·zp_0 + 16·Σ_{n=1…N−1} zp_n·conj(zp_{n−1}) (exakt, s44);  a = vek(mant24(AS)).phase (AS = 0 →
       a = 0). Paare (Referenz, 0), (0, 1), … , (N − 2, N − 1); die Referenz ist Stützstelle mit dem Wert 1 ≙ PD/16
       wie in F2-3. (steuer._korrektur „dreh“ nimmt nur die N − 1 inneren Paare; das Paar mit der Referenz senkt den
       Fehler der Steigung vor allem bei N = 4, gemessen in ergebnis/steuer_c3.txt.)
    4* φ_n = vorw ? 0 : wrap18(rshr(a·D2_n, 1))  (= a·Δ_n; a·D2 s21, keine Tafel);  c_n = vorw ? (65536, 0) :
       rot(65536, 0, wrap18(−φ_n))
    5  zr_n = sat_WZ(rshr(zp_n·c_n, 16));  S0 = Σ_n zr_n (s22);  S1 = Σ_n D6_n·zr_n (s25)
    6* X0 = sat_25(16·S0 − vorw·N·PD) je Komponente (nur der Realteil bekommt −N·PD);  X1 = vorw ? S1 : 0 (s25).
       Die Sättigung hält X0 im 25-bit-Eingang des Multiplizierers. Rechnerisch reicht 16·S0 − N·PD bei Form 2 bis
       s26 (|Σ zr| > 2^20, also 8 von 9 Pilotsummen am Anschlag), bei Form 3 nur bis s25 (dort greift sie nie).
       Feld x0_sat = 1, wenn sie gegriffen hat (gemessen: nie, steuer_c3.txt).
    7  NQ22 = usat_29(schieb(nn, SZ − 2));  DEN0 = max(A0·PD + vorw·(NQ22 << 8), 2^(K0 − 1)),  DEN1 ebenso mit A1, K1
       (u38);  nb_k, mD_k, R0 = divu(CN0, mD0), R1 = divu(CN1, mD1) wie F2-7                         Divisionen 2, 3
    8  G0 = sat_18(rshr(X0·R0, nb0 − K0)),  G1 = sat_18(rshr(X1·R1, nb1 − K1))      (X·R s42; Schiebung 0 … 31)
    9  u_n = vorw ? sat_18(65536 + G0 + D6_n·G1) : G0  (D6·G1 s23);  d_n = sat_18(rshr(c_n·conj(u_n), 16)),
       γ_n = usat_18(rshr(|u_n|², 16)),  Γ_n = rshr(γ_n·AQ[2], 16)  wie F2-9
G3  (E2) wie F3 für die Zellen j = 0 … 40·N − 1 (Blocksymbol n = j div 40, Träger i = Lage): Softwert e = 2j + i ist
    Sendebit e des Blocks (e = 0 … 80·N − 1, Sendebit e = Ring[e mod L]; Pufferadresse {i[2:0], j[9:0]}); weiter in
    ng/sim/steuer_fest.py (Blockart 1 Systemblock, 2 Anfrage: Ringsumme, Softbit, Dekoder ng_tbv, Prüfsumme).
G4  Kontext aus wie F4 mit der Steigung a aus G2-3. (Das UE schreibt ihn nach Form 2 fort, die BS nach Form 3 nicht,
    Naht §4.1; das Modell liefert ihn in beiden Fällen.)
Wertebereiche Formen 2/3: zp s19; PD·zp_0 s37; 16·zp·conj(zp) s40, über N − 1 Paare s43; AS s44; a·D2 s21; zr s18;
    S0 s22; S1 s25; X0 s25 (gesättigt), X1 s25; A·PD u33; DEN u38 (nb ≤ 38); X·R s42; D6·G1 s23; u, c, d s18; γ u18; Γ u17.
Gegenüber Form 1 ändern sich: Zahl, Lage und Pilotzeilen der Fenster (G1), die Paare der Steigung, die Lagegewichte
D2/D6 und A0/A1 (G2) und die Sättigung von X0; G0, G3, G4 sind die Rechenwerke von Form 1.

================================================================================================== C4 (Kontext getrennt, Zeitlagewächter, zweite Rauschsumme)
Meilenstein C4 (ng/fpga/c4_naht.md §3.3, §13; einbau_plan_c.md §5.4 C4.1). Drei Ergänzungen im R-Teil und im Kontext
aus, also für alle Formen. Mit den Vorgaben (Kontext ohne m, tau_sprung = 0) ist jedes bisherige Ergebnisfeld und der
Kontext aus Bit für Bit wie bis C3 – die Abschnitte oben beschreiben diesen Fall und gelten unverändert.
C1  Zweite Rauschsumme (nach R5; nur für den Rauschring der Töne in ng_ton_det, geht in keine andere Größe ein):
        PUA = Σ |Y0|² über die 16 ungeraden Träger mit |k| ≥ 7   (UNGERADE_AUSSEN_I; exakt)
        PUS = usat_40(PUA + (PUA >> 2) + (PUA >> 3))             (= 11/8·PUA: die Skala der 22 Zellen von PU)
    Breiten: |Y0|² ≤ 2^35 (Y0 s18), also PUA ≤ 2^39 (u40 wie PU) und PUS ≤ 11·2^36 < 2^40 – die Sättigung greift mit
    W_Y = 18 nie, sie steht für andere Parametersätze. Rundung: zwei abschneidende Schiebungen, PUS liegt um höchstens
    13/8 Einheiten unter 11/8·PUA. Rechenwerk: Schieben und zwei Additionen, kein Multiplizierer; PUA ist ein
    Zwischenstand der vorhandenen Summe PU (die 16 äußeren Träger zuerst oder getrennt aufsummiert).
C2  Kontext mit eigenem Zähler: Kontext(B, getrennt=True) trägt zusätzlich m (u4: Zahl der Schlitze im Kanalmittel
    hg/nn, sättigt bei 15) und tau (s9: Zeitlage tau8 des letzten Schlitzes; tau8 liegt in −144 … +112). n zählt
    weiter die Schlitze der Frequenzkenntnis. Ohne getrennten Kontext (m = tau = None) gilt km = n, der Wächter ist aus.
C3  Zeitlagewächter und Kontextfilter (in K und R7 tritt m_e an die Stelle von n; Schalter tau_sprung 0 … 15 in
    1/8 Abtastwert, 0 = aus):
        km = ktx.m (bzw. ktx.n);   sprung = (tau_sprung > 0) ∧ (km > 0) ∧ (|tau8 − ktx.tau| ≥ tau_sprung)
        m_e = sprung ? 0 : km;     sh_k = min(SHTAB[m_e], sh_max)
        K:   gemittelt wird bei mitteln = 1 und m_e > 0 (statt n > 0), Gewicht 2^−sh_k für hg und nn (statt 2^−sh)
        R7:  vn = (VT[mitteln ? sh_max : 0][m_e]·mn) >> 9      (statt Index n)
    Unverändert aus n: Anfangsschlitz und Δθ (R3), Grobaufsicht (R3), sh = min(SHTAB[ktx.n], sh_max) und
    dtheta' = wrap32(Δθ + rshr(a·KF68, 10 + sh)), vorw der Formen 1 … 3 (ktx.n ≥ 1).
    Breiten: tau8 − ktx.tau liegt in −256 … +256 (s10), der Betrag in 0 … 256 (u9), verglichen mit u4. Kein
    Multiplizierer und keine neue Tafel (VT und SHTAB bekommen nur einen anderen Index); tau8 (R6) liegt vor K vor.
C4  Kontext aus, nur bei getrenntem Kontext zusätzlich:  m' = verloren ? 0 : (mitteln ? min(m_e + 1, 15) : 1);
    tau' = tau8.  Alles andere wie bisher (n', dtheta', e', hg', nn', cf').
    Folgen: nach einem Schlitz ohne Mittelung steht m = 1 (im Kontext liegt genau eine Einzelschätzung) – wird die
    Mittelung danach eingeschaltet, beginnt sie richtig mit dem Gewicht 1/2 und VT[sh_max][1]. Ein Befehl „hg_neu“
    (m ← 0; nachfuehrung_fest.hg_neu) und der Wächter lassen die Frequenzkenntnis (n, dtheta, cf) stehen.
Gleichheit mit dem Stand C3: mit tau_sprung = 0 und m = n am Eingang ist jedes Ergebnisfeld gleich; bei mitteln = 1
    bleibt m' = n', bei mitteln = 0 geht m in nichts ein (VT-Zeile 0 ist für alle Indizes 256).
Neue Ergebnisfelder (ERGEBNIS_FELDER_C4; bei jeder Form, schon mit bis = "R8"): PUA, PUS, km, sprung, sh_k.
Der Ablauf über Unterrahmen (wer wann welchen Kontext liest und schreibt), die Befehle hg_neu und loeschen und die
Messung stehen in ng/sim/nachfuehrung_fest.py und nachfuehrung_fest_messung.py.

================================================================================================== Sender
S1  Bits in Sendereihenfolge f (Qm je Zelle, Bit 0 zuerst) → je Achse Muster aus den Bits 0, 2, 4, … (I) bzw.
    1, 3, 5, … (Q), erstes Bit = höchstwertiges → Zellwert MAP[Qm][Muster], s20.8 in I16-Einheiten:
    MAP = Vorzeichen·round(|c|·AUSST·256/√(den·44)), c = ungerader Pegel, den = 2, 10, 42, 170 (wie tx.cell_value).
S2  Raster: Symbol 0: (a + jb)·EINHEIT auf den 22 geraden Trägern (REF);  Symbole 1 … 13: PIL[m][p]·EINHEIT (reell)
    auf den Piloten, Zellen auf den 40 Datenträgern aufsteigend; alle übrigen Plätze 0.  EINHEIT = MAP-Einheit 1,0.
S3  IFFT: hnap_fft64 mit DW = 27, INVERSE = 1, TWF = 18 → x[0 … 63] (s27.8); Abtastwert n = 0 … 67 des Symbols =
    x[(n + 60) mod 64].
S4  Fenster W1 und Wandlung: Abtastwert 0 der Symbolperiode p: v = x_p[60] + x_{p−1}[0] (fehlendes Symbol = 0),
    I16 = sat_16(trunc0(v, 9)); alle anderen: I16 = sat_16(trunc0(x_p[(n + 60) mod 64], 8)).
    (trunc0 = Abschneiden zur Null wie hnap_ofdm_tx.)  Nach dem letzten Symbol folgt noch ein Wert (Auslauf).
S5  Tiefpass G33 bei 256 kS/s: y[n] = sat_16(rshr(Σ_{k=0…32} G33[k]·v[n − k], 17)), G33 s18 mit 17 Bruchbits,
    symmetrisch; Laufzeit 16 Abtastwerte. Schnittstelle zu hnap_rate_tx: s16 I/Q je tx_stb wie bisher.

================================================================================================== Schnittstellen
  Param(...)                    Wortbreiten und Messvarianten; FEST = festgelegter Satz
  Kontext(B, getrennt=False)    Vorwissen: n (u4), dtheta (s32), e (u4), hgr/hgi (22 × s(WY)), nn (u40), cfr/cfi (s24);
                                getrennt = True (C4): zusätzlich m (u4), tau (s9), sonst m = tau = None
  empfange(sr, si, n0, qm, ktx, par=FEST, mitteln=1, sh_max=2, gerade=1, komplex=1)
        sr, si (B, L) ganze Zahlen s16;  → dict mit allen Zwischenergebnissen (Schlüssel siehe ERGEBNIS_FELDER),
        darunter "soft" (B, E) in Reihenfolge e (sb_idx) und "ktx" (Kontext aus)
  empfange(…, tau_sprung=0), empfange_steuer(…, tau_sprung=0), empfange_block(…, tau_sprung=0)
        C4: Zeitlagewächter in 1/8 Abtastwert (0 = aus; wirkt nur mit getrenntem Kontext), Kopf „C4“
  empfange(…, form=1, maske=M, vorw=None) = empfange_steuer(sr, si, n0, ktx, M, par, mitteln, sh_max, vorw, bis)
        Form 1 (Steuerbereich); Felder ERGEBNIS_FELDER_F1, "soft" (B, 240) in Reihenfolge e = 2j + i
  steuer_ab_d1(Xr, Xi, e_se, eref, H_r, H_i, gs, SZ, nn, PH, maske, vorw)   F1–F3 allein aus den Eingängen von ng_eq
  f1_tafel(maske)               Konstanten des Schätzers je maske (für schlitz_form.hex)
  empfange(…, form=2 | 3, vorw=None) = empfange_block(sr, si, n0, ktx, form, par, mitteln, sh_max, vorw, bis)
        Formen 2 und 3 (Systemblock, Anfrage); Felder ERGEBNIS_FELDER_FB, "soft" (B, 80·N) in Reihenfolge e = 2j + i
  block_ab_d1(Xr, Xi, e_blk, eref, H_r, H_i, gs, SZ, nn, PH, form, vorw)   G1–G3 allein aus den Eingängen von ng_eq
  fb_tafel(form)                Konstanten des Schätzers der Formen 2 und 3 (für schlitz_form.hex)
  kontext_vorw0(B)              Kontext „Vorwissen Ablage 0“ (n = 1, sonst 0) der BS für Form 3 (Naht §4.1, sj_vorw0)
  Sender(ausst).sende(qm, bits_f) → dict (zellen, X, roh, vor, nach)
  tabellen()                    alle Tabellen für ng/rtl/gen/schlitz_rom.py
"""
import math
import os
import sys

sys.dont_write_bytecode = True                    # fpga/ wird nur gelesen: dort keine .pyc anlegen
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
FPGA_MODEL = os.path.normpath(os.path.join(HIER, "..", "..", "fpga", "model"))
if FPGA_MODEL not in sys.path:
    sys.path.insert(0, FPGA_MODEL)
from hnap_fxp import cordic as fx_cordic          # noqa: E402  (bitgenaue Modelle des Bestands, nur gelesen)
from hnap_fxp import divu as fx_divu              # noqa: E402
from hnap_fxp import fft64 as fx_fft64            # noqa: E402
from hnap_fxp import fixed as fx                  # noqa: E402
from hnap_fxp import nco as fx_nco                # noqa: E402

import ldpc_fest as lf                            # noqa: E402
import schlitz                                    # noqa: E402
import stufen                                     # noqa: E402
from qam import QAM                               # noqa: E402

# ---------------------------------------------------------------------------------------------------- Raster
NFFT, CP, SYM, NSYM = 64, 4, 68, 14
NDAT = NSYM - 1                                   # 13 Datensymbole
RUECK = 2                                         # FFT-Fenster um 2 Abtastwerte in die Schutzzeit vorgezogen
FS = 256000.0
_SL = schlitz.Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
TRAEGER = [int(k) for k in _SL.traeger]           # 44 Träger aufsteigend
NT = len(TRAEGER)
BIN = np.array([k % NFFT for k in TRAEGER])
GERADE_I = np.array([i for i, k in enumerate(TRAEGER) if k % 2 == 0])     # Index in TRAEGER, 22 Stück
UNGERADE_I = np.array([i for i, k in enumerate(TRAEGER) if k % 2 != 0])
UNGERADE_AUSSEN_I = np.array([i for i, k in enumerate(TRAEGER) if k % 2 != 0 and abs(k) >= 7])   # 16 Stück (C4: PUA)
assert len(UNGERADE_AUSSEN_I) == 16 and set(UNGERADE_AUSSEN_I) <= set(UNGERADE_I)
NG = len(GERADE_I)
PILOT_I = np.array([int(i) for i in _SL.pi])      # 5, 16, 27, 38
DATEN_I = np.array([int(i) for i in _SL.di])      # 40 Stück
ND = len(DATEN_I)
ZELLEN = NDAT * ND                                # 520
assert ZELLEN == stufen.ZELLEN and list(PILOT_I) == [5, 16, 27, 38]
REF_A = np.array([int(v.real) for v in _SL.ref], dtype=np.int64)          # Vorzeichen der Referenzfolge (Realteil)
REF_B = np.array([int(v.imag) for v in _SL.ref], dtype=np.int64)          # (Imaginärteil)
PIL = np.array(_SL.pwert.real, dtype=np.int64)                            # (13, 4) Pilotvorzeichen
PAAR = np.nonzero(np.diff(np.array(TRAEGER)[GERADE_I]) == 2)[0]           # 20 Paare j, j+1 für die Zeitlage
ZELLE_M = np.repeat(np.arange(NDAT), ND)          # Datensymbol-Index m je Zelle
ZELLE_I = np.tile(DATEN_I, NDAT)                  # Trägerindex i je Zelle

# ---------------------------------------------------------------------------------------------------- Wortbreiten
W_ROH = 16                                        # Abtastwerte, Fensterwerte nach dem Mischen (hnap_rx_load)
W_FFT = fx_fft64.DW_RX                            # 24: FFT-Ausgang
E_MAX = 14                                        # Blockexponent 0 … 14 (hnap_rx_load)
W_PH = fx_cordic.PH_W                             # 18: Phase, 2^18 = 2π
W_CORDIC = fx_cordic.IN_W                         # 24: CORDIC-Eingang
DIV_FRAC = 17                                     # FRAC der vorhandenen hnap_divu-Instanz
W_DREH = 18                                       # Einheitswurzeln, Dreher c_m, d_m, g0, g1, u_m: s18 mit F = 16
F_DREH = 16
EINS = 1 << F_DREH
W_SOFT = lf.FEST.wk                               # 6: Softwert, −31 … +31
SOFT_MAX = lf.FEST.kmax
W_KTX_N = 4                                       # Schlitzzähler im Kontext, sättigt bei 15
KTX_N_MAX = 15
W_KTX_M, KTX_M_MAX = 4, 15                        # C4: eigener Zähler des Kanalmittels (getrennter Kontext), sättigt bei 15
W_KTX_TAU = 9                                     # C4: Zeitlage tau8 des letzten Schlitzes im Kontext (s9, −144 … +112)
TAU_SPRUNG_MAX = 15                               # C4: Schalter tau_sprung des Zeitlagewächters, u4 (0 = aus)
W_NN = 40                                         # Summen der Betragsquadrate PG, PU, PH, nn
W_CF = 24                                         # Grobaufsicht: gemittelte Hälftenkorrelation (Mantisse)
SHL_MAX = 47
SHTAB = (0, 1, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3)       # Gewicht 2^−SHTAB[n] im Schlitz mit Zählerstand n
GROB_SCHWELLE = int(round((1 << W_PH) * 4.0 / 17.0))           # 61681: |Phase| darüber = mehr als 1882 Hz Restablage
KF68 = int(round((1 << 14) / 68.0 * (1 << 10)))                # 246724: Frequenzwort je Phaseneinheit der Steigung
C13 = int(round((1 << 16) / 13.0))                             # 5041
C182 = int(round((1 << 20) / 182.0))                           # 5761
N13 = int(round((1 << 26) / 13.0))                             # Zähler der Division für g0 (= 2^23·8/13)
N182 = int(round((1 << 30) / 182.0))                           # Zähler der Division für g1 (= 2^23·128/182)
CW = tuple(int(round(256 * (10 ** (d / 10.0) + 0.5))) for d in (4.0, 12.0, 20.0))    # 771, 4186, 25728
PUFFER_ADRESSE = "{i[2:0], j[9:0]}"               # Softwertpuffer: Adresse = i·1024 + j, Strombit sb_idx = i·520 + j
AUSSTEUERUNG = 8196                               # Effektivwert des Sendesignals in I16-Einheiten (wie der Bestand)
W_ZELLE, F_ZELLE = 20, 8                          # Sendezelle s20.8 (tx.FMT_M1)
W_IFFT, TWF_TX = fx_fft64.DW_TX, fx_fft64.TWF_TX  # 27, 18
W_G33, F_G33, N_G33 = 18, 17, 33
QM_DEN = {2: 2, 4: 10, 6: 42, 8: 170}
M32 = (1 << 32) - 1


class Param:
    """Wortbreiten der neuen Stufen. FEST ist die Vorgabe für das RTL; andere Werte nur für Vergleichsmessungen."""

    def __init__(self, w_y=18, sh_y=2, w_v=12, f_v=11, w_z=18, n_z=14, f_g=2, cap=12, gewichtet=False, w_q=6,
                 skala=None, p_roh=False):
        self.w_y = w_y            # Y, Hg, hg, H: s(w_y)
        self.sh_y = sh_y          # Y = rshr(X, sh_y + e_s − e_ref)
        self.w_v, self.f_v = w_v, f_v     # Kanalfilter-Matrix V: s(w_v) mit f_v Bruchbits
        self.w_z = w_z            # z, zp, x, y: s(w_z); G: u(w_z)
        self.n_z = n_z            # SZ = 2·nh − n_z
        self.f_g = f_g            # Bruchbits von gs und G gegen x
        self.cap = cap            # Obergrenze des Signal-Rausch-Abstands für die Skala: 2^cap (36,1 dB)
        self.gewichtet = gewichtet        # Phasengerade gewichtet mit |zp| (nur Messung, nicht RTL-Vorgabe)
        self.w_q = w_q            # Bits der Gewichte (nur gewichtet)
        self.skala = skala        # Faktor auf die Skala S statt SKALA_FAKTOR (nur Messung); None = festgelegt
        self.p_roh = p_roh        # komplex = 0 ohne die Phase der komplexen Geraden: d_m = c_m (nur Messung)

    def name(self):
        return "Y%d>>%d V%d.%d z%d/%d G.%d cap%d %s%s%s" % (
            self.w_y, self.sh_y, self.w_v, self.f_v, self.w_z, self.n_z, self.f_g, self.cap,
            "gew%d" % self.w_q if self.gewichtet else "ungew", "" if self.skala is None else " S*%g" % self.skala,
            " p_roh" if self.p_roh else "")


FEST = Param()
BREIT = Param(w_y=24, sh_y=0, w_v=24, f_v=23, w_z=24, n_z=18, f_g=4, gewichtet=True, w_q=20)   # „breite Worte" (Selbstprüfung)

# ---------------------------------------------------------------------------------------------------- Tabellen
_TW_C, _TW_S = fx_fft64.twiddle_table(F_DREH)
W64_R = np.array([_TW_C[n] if n < 32 else -_TW_C[n - 32] for n in range(64)], dtype=np.int64)      # cos(2πn/64)·2^16
W64_I = np.array([_TW_S[n] if n < 32 else -_TW_S[n - 32] for n in range(64)], dtype=np.int64)      # sin(2πn/64)·2^16
RAMPE_G = np.array([(3 * TRAEGER[i]) % 64 for i in GERADE_I])              # Index der Rampe je geradem Träger
RAMPE_T = np.array([(3 * k) % 64 for k in TRAEGER])                       # Index der Rampe je Träger
SIN_ROM = np.array(fx_nco.SIN_ROM, dtype=np.int64)
ATAN = np.array(fx_cordic.ATAN, dtype=np.int64)
_V = {}


def v_gleit():
    """Die vier reellen Matrizen V (44 × 22) aus schlitz.Schlitz.W: W = D_t·V·D_g^H"""
    al = 2 * np.pi * 3 / 64.0
    dt = np.exp(-1j * al * np.array(TRAEGER))
    dg = np.exp(-1j * al * np.array(TRAEGER)[GERADE_I])
    aus = []
    for W in _SL.W:
        v = (np.conj(dt)[:, None] * W) * dg[None, :]
        assert np.max(np.abs(v.imag)) < 1e-9 and np.max(np.abs(v.real - v.real[::-1, ::-1])) < 1e-9
        aus.append(v.real)
    return aus


def v_tabelle(f_v=11, w_v=12):
    """(4, 44, 22) ganze Zahlen: V mit f_v Bruchbits; Zeilen 22 … 43 aus der Punktsymmetrie (nur 0 … 21 im ROM)"""
    if (f_v, w_v) not in _V:
        t = np.zeros((4, NT, NG), dtype=np.int64)
        for w, v in enumerate(v_gleit()):
            q = np.round(v[:22] * (1 << f_v)).astype(np.int64)
            assert np.abs(q).max() < (1 << (w_v - 1))
            t[w, :22] = q
            t[w, 22:] = q[::-1, ::-1]
        _V[(f_v, w_v)] = t
    return _V[(f_v, w_v)]


def v_rauschanteil(sh_max):
    """v(n), n = 0 … 15: Rauschanteil der gemittelten Kanalschätzung nach n + 1 Schlitzen bei Gewichten 2^−min(SHTAB, sh_max)"""
    v, aus = 1.0, []
    for n in range(KTX_N_MAX + 1):
        g = 2.0 ** -min(SHTAB[n], sh_max)
        v = 1.0 if n == 0 else (1 - g) ** 2 * v + g * g
        aus.append(v)
    return aus


VT = np.array([[int(round(256 * v)) for v in v_rauschanteil(s)] for s in range(4)], dtype=np.int64)     # [sh_max][n], u9


def _qam_tabellen(qm):
    """Je Achse: Pegel c (ungerade ganze Zahlen) je Muster; Muster je hartem Index; TA, TB (L × m)"""
    q = QAM(qm)
    m, L = q.m, 1 << q.m
    A = float(np.min(np.abs(q.pegel)))
    c = np.round(q.pegel / A).astype(np.int64)                  # je Muster
    ordn = np.argsort(c)                                        # Muster je hartem Index (Pegel aufsteigend)
    cs = c[ordn]
    assert list(cs) == list(range(-(L - 1), L, 2))
    ta = np.zeros((L, m), dtype=np.int64)
    tb = np.zeros((L, m), dtype=np.int64)
    for h in range(L):
        for k in range(m):
            bh = q.bit[k][ordn[h]]
            kand = [j for j in range(L) if q.bit[k][ordn[j]] != bh]
            ab = sorted(abs(int(cs[j] - cs[h])) for j in kand)
            assert len(ab) == 1 or ab[0] < ab[1]                # nächster Pegel mit anderem Bitwert ist eindeutig
            cn = int(cs[min(kand, key=lambda j: abs(int(cs[j] - cs[h])))])
            sg = 1 if not bh else -1
            al, be = sg * (-2 * (cn - int(cs[h]))), sg * (cn * cn - int(cs[h]) ** 2)
            assert al % 4 == 0 and be % 8 == 0
            ta[h, k], tb[h, k] = al // 4, be // 8
    return A, c, ordn, ta, tb


QAM_A, QAM_C, QAM_ORDN, TA, TB = {}, {}, {}, {}, {}
for _qm in (2, 4, 6, 8):
    QAM_A[_qm], QAM_C[_qm], QAM_ORDN[_qm], TA[_qm], TB[_qm] = _qam_tabellen(_qm)
AQ = {qm: int(round(QAM_A[qm] * (1 << 16))) for qm in (2, 4, 6, 8)}       # 46341, 20724, 10112, 5027


# Faktor auf die Skala S des Decoders (ldpc_fest.SKALA6) je Modulation, festgelegt nach schlitz_fest_messung.py Teil S:
# Rauschleistung und Kanal sind hier geschätzt, die Softwerte dadurch etwas zu sicher
SKALA_FAKTOR = {2: 1.0, 4: 1.0, 6: 2.0 ** -0.5, 8: 2.0 ** -0.5}


def skala_konst(qm, faktor=None):
    """(KC, KE): KC = round(88·S·A·faktor·2^KE) mit 2^22 ≤ KC < 2^23; faktor None = festgelegter SKALA_FAKTOR"""
    faktor = SKALA_FAKTOR[qm] if faktor is None else faktor
    kq = 88.0 * lf.SKALA6[qm] * QAM_A[qm] * faktor
    ke = 22 - int(math.floor(math.log2(kq)))
    kc = int(round(kq * (1 << ke)))
    if kc >= (1 << 23):
        ke, kc = ke - 1, int(round(kq * (1 << (ke - 1))))
    assert (1 << 22) <= kc < (1 << 23)
    return kc, ke


KC = {qm: skala_konst(qm)[0] for qm in (2, 4, 6, 8)}
KE = {qm: skala_konst(qm)[1] for qm in (2, 4, 6, 8)}


def mapper_tabelle(qm, ausst=AUSSTEUERUNG):
    """Zellwert je Achsenmuster (2^(Qm/2) Einträge, s20.8): Vorzeichen·round(|c|·ausst·256/√(den·44))"""
    return np.array([(1 if c > 0 else -1) * fx.round_div_sqrt(abs(int(c)) * (ausst << F_ZELLE), QM_DEN[qm] * NT)
                     for c in QAM_C[qm]], dtype=np.int64)


def einheit(ausst=AUSSTEUERUNG):
    """Zellwert 1,0 (Pilot, Referenzachse): round(ausst·256/√44)"""
    return fx.round_div_sqrt(ausst << F_ZELLE, NT)


_G33 = None


def g33():
    """33 Koeffizienten s18 (17 Bruchbits) des Sendetiefpasses, aus spektrum_form.kaiser_tp wie funkversuch.py"""
    global _G33
    if _G33 is None:
        import spektrum_form
        h = spektrum_form.kaiser_tp(N_G33, FS, "rand", stufen.N_SEITE * 4.0)[0]
        q = np.round(h * (1 << F_G33)).astype(np.int64)
        q[N_G33 // 2 + 1:] = q[:N_G33 // 2][::-1]                # Symmetrie erzwingen (17 verschiedene Werte)
        assert np.abs(q).max() < (1 << (W_G33 - 1)) and (q == q[::-1]).all()
        _G33 = q
    return _G33


def tabellen(par=FEST, ausst=AUSSTEUERUNG):
    """Alle Tabellen des Modells für die ROM-Erzeugung (ng/rtl/gen/schlitz_rom.py)"""
    return {"ref_a": REF_A, "ref_b": REF_B, "pil": PIL, "v": v_tabelle(par.f_v, par.w_v), "w64_r": W64_R, "w64_i": W64_I,
            "ta": TA, "tb": TB, "map": {qm: mapper_tabelle(qm, ausst) for qm in (2, 4, 6, 8)}, "einheit": einheit(ausst),
            "g33": g33(), "vt": VT, "cw": CW, "kc": KC, "ke": KE, "aq": AQ, "shtab": SHTAB}


# ---------------------------------------------------------------------------------------------------- Grundrechnung
def bl(x):
    """Bitlänge ganzer Zahlen ≥ 0 (Feld); exakt bis 2^52"""
    x = np.asarray(x, dtype=np.int64)
    assert x.size == 0 or (x.min() >= 0 and x.max() < (1 << 52))
    return np.frexp(x.astype(np.float64))[1].astype(np.int64)


def rshr(x, n):
    """(x + 2^(n−1)) >> n für n ≥ 1, x für n = 0; n Zahl oder Feld (≥ 0)"""
    if np.isscalar(n):
        return x if n == 0 else (x + (1 << (n - 1))) >> n
    n = np.asarray(n, dtype=np.int64)
    return (x + np.where(n > 0, np.left_shift(1, np.maximum(n, 1) - 1), 0)) >> n


def schieb(x, n):
    """rshr(x, n) für n ≥ 0, x << −n für n < 0 (n Feld)"""
    n = np.asarray(n, dtype=np.int64)
    return np.where(n >= 0, rshr(x, np.maximum(n, 0)), x << np.maximum(-n, 0))


def sat(x, w):
    return np.clip(x, -(1 << (w - 1)), (1 << (w - 1)) - 1)


def usat(x, w):
    return np.minimum(x, (1 << w) - 1)


def wrap(x, w):
    m = 1 << w
    x = x & (m - 1)
    return np.where(x >= (m >> 1), x - m, x)


def mant24(re, im):
    sh = np.maximum(0, bl(np.abs(re) | np.abs(im)) - (W_CORDIC - 1))
    return re >> sh, im >> sh


def cmul(ar, ai, br, bi):
    return ar * br - ai * bi, ar * bi + ai * br


def cmulk(ar, ai, br, bi):
    """a·conj(b)"""
    return ar * br + ai * bi, ai * br - ar * bi


def v_mix_down(xi, xq, theta):
    """wie nco.mix_down (hnap_nco): y = x·e^{−jθ}, s16"""
    idx = (((theta + (1 << 21)) & M32) >> 22) & 0x3FF
    s, c = SIN_ROM[idx], SIN_ROM[(idx + 256) & 0x3FF]
    return sat((xi * c + xq * s + (1 << 14)) >> 15, 16), sat((xq * c - xi * s + (1 << 14)) >> 15, 16)


_FFT_PLAN = {}


def v_fft64(re, im, dw=W_FFT, inverse=False, twf=fx_fft64.TWF_RX):
    """wie fft64.fft64 (hnap_fft64), über die letzte Achse (64); Überlauf ist ein Fehler (kommt im Entwurf nicht vor)"""
    if twf not in _FFT_PLAN:
        C, S = fx_fft64.twiddle_table(twf)
        plan = []
        for s in range(1, 7):
            m, half = 1 << s, 1 << (s - 1)
            ia = np.array([g + j for g in range(0, 64, m) for j in range(half)])
            t = np.array([j * (64 // m) for g in range(0, 64, m) for j in range(half)])
            plan.append((ia, ia + half, np.array([C[x] for x in t], dtype=np.int64), np.array([S[x] for x in t], dtype=np.int64)))
        _FFT_PLAN[twf] = plan
    ar = np.empty(re.shape, dtype=np.int64)
    ai = np.empty(im.shape, dtype=np.int64)
    ar[..., fx_fft64.BITREV] = re
    ai[..., fx_fft64.BITREV] = im
    rnd = 1 << (twf - 1)
    for ia, ib, c, s in _FFT_PLAN[twf]:
        wi = s if inverse else -s
        br, bi = ar[..., ib], ai[..., ib]
        pr = (c * br - wi * bi + rnd) >> twf
        pi = (c * bi + wi * br + rnd) >> twf
        xr, xi = ar[..., ia], ai[..., ia]
        ar[..., ia], ai[..., ia], ar[..., ib], ai[..., ib] = xr + pr, xi + pi, xr - pr, xi - pi
    gr = 1 << (dw - 1)
    assert ar.min() >= -gr and ar.max() < gr and ai.min() >= -gr and ai.max() < gr, "FFT-Überlauf"
    return ar, ai


def _cordic_norm(x, y):
    m = np.maximum(np.abs(x), np.abs(y))
    s = (W_CORDIC - 1) - (bl(np.maximum(m, 1)) - 1)
    return x << (s + fx_cordic.GB), y << (s + fx_cordic.GB), s


def _kcomp(v):
    return (v * fx_cordic.KINV + (1 << (fx_cordic.K_FRAC - 1))) >> fx_cordic.K_FRAC


def v_vek(x, y):
    """wie cordic.vector (hnap_cordic, Vektormodus): → (Phase s18, Betrag mag u25)"""
    x = np.asarray(x, dtype=np.int64)
    y = np.asarray(y, dtype=np.int64)
    g = 1 << (W_CORDIC - 1)
    assert x.min() >= -g and x.max() < g and y.min() >= -g and y.max() < g
    null = (x == 0) & (y == 0)
    neg = x < 0
    x, y = np.where(neg, -x, x), np.where(neg, -y, y)
    z = np.where(neg, -fx_cordic.Z_PI, 0)                        # wrap24(2^23) = −2^23
    x, y, s = _cordic_norm(x, y)
    for i in range(fx_cordic.NITER):
        xs, ys = x >> i, y >> i
        p = y >= 0
        x, y = np.where(p, x + ys, x - ys), np.where(p, y - xs, y + xs)
        z = wrap(z + np.where(p, ATAN[i], -ATAN[i]), fx_cordic.Z_W)
    ph = wrap((z + (1 << (fx_cordic.Z_W - W_PH - 1))) >> (fx_cordic.Z_W - W_PH), W_PH)
    mm = _kcomp(x)
    mag = (mm + np.left_shift(1, s + fx_cordic.GB - 1)) >> (s + fx_cordic.GB)
    return np.where(null, 0, ph), np.where(null, 0, mag)


def v_rot(x, y, w):
    """wie cordic.rotate (hnap_cordic, Rotationsmodus): (x + jy)·e^{jw}, w s18 → s25"""
    x, y, w = np.broadcast_arrays(np.asarray(x, dtype=np.int64), np.asarray(y, dtype=np.int64), np.asarray(w, dtype=np.int64))
    g = 1 << (W_CORDIC - 1)
    assert x.min() >= -g and x.max() < g and y.min() >= -g and y.max() < g
    assert w.min() >= -(1 << (W_PH - 1)) and w.max() < (1 << (W_PH - 1))
    null = (x == 0) & (y == 0)
    z = w << (fx_cordic.Z_W - W_PH)
    um = (z > fx_cordic.Z_HALF_PI) | (z < -fx_cordic.Z_HALF_PI)
    x, y = np.where(um, -x, x), np.where(um, -y, y)
    z = np.where(um, wrap(z - fx_cordic.Z_PI, fx_cordic.Z_W), z)
    x, y, s = _cordic_norm(x, y)
    for i in range(fx_cordic.NITER):
        xs, ys = x >> i, y >> i
        p = z >= 0
        x, y = np.where(p, x - ys, x + ys), np.where(p, y + xs, y - xs)
        z = np.where(p, z - ATAN[i], z + ATAN[i])
    sh = s + fx_cordic.GB
    h = np.left_shift(1, sh - 1)
    return np.where(null, 0, (_kcomp(x) + h) >> sh), np.where(null, 0, (_kcomp(y) + h) >> sh)


def v_divu(n, d, frac=DIV_FRAC):
    """wie divu.divu (hnap_divu): ⌊n·2^frac/d⌋, gesättigt auf 2^24 − 1 (auch bei d = 0)"""
    n = np.asarray(n, dtype=np.int64)
    d = np.asarray(d, dtype=np.int64)
    assert n.min() >= 0 and n.max() < (1 << 24) and d.min() >= 0 and d.max() < (1 << 24)
    q = (n << frac) // np.maximum(d, 1)
    return np.where((d == 0) | (q > fx_divu.QMAX), fx_divu.QMAX, q)


# ---------------------------------------------------------------------------------------------------- Kontext
class Kontext:
    """Vorwissen je Verbindung (B Verbindungen nebeneinander). Anfangszustand = kein Vorwissen (n = 0, alles 0).
    getrennt = True (C4, Kopf „C4“): zusätzlich m (eigener Zähler des Kanalmittels) und tau (Zeitlage des letzten
    Schlitzes) als Nullfelder; sonst m = tau = None und der Kontextfilter rechnet mit m = n wie bis C3. FELDER nennt
    nur die Felder bis C3 (Dateiformate der Vektoren); die beiden neuen stehen in FELDER_C4."""
    FELDER = ("n", "dtheta", "e", "hgr", "hgi", "nn", "cfr", "cfi")
    FELDER_C4 = ("m", "tau")

    def __init__(self, B, getrennt=False):
        self.n = np.zeros(B, dtype=np.int64)              # u4: Schlitze seit dem (Neu-)Anfang, sättigt bei 15
        self.dtheta = np.zeros(B, dtype=np.int64)         # s32: Frequenzwort (2^32 = 2π je Abtastwert)
        self.e = np.zeros(B, dtype=np.int64)              # u4: Blockexponent, auf den hg und nn bezogen sind
        self.hgr = np.zeros((B, NG), dtype=np.int64)      # 22 × s(WY): gemittelter Kanal auf den geraden Trägern
        self.hgi = np.zeros((B, NG), dtype=np.int64)
        self.nn = np.zeros(B, dtype=np.int64)             # u40: gemittelte Rauschsumme (22 ungerade Träger)
        self.cfr = np.zeros(B, dtype=np.int64)            # s24: Grobaufsicht, gemittelte Hälftenkorrelation
        self.cfi = np.zeros(B, dtype=np.int64)
        self.m = np.zeros(B, dtype=np.int64) if getrennt else None      # C4, u4: Schlitze im Kanalmittel, sättigt bei 15
        self.tau = np.zeros(B, dtype=np.int64) if getrennt else None    # C4, s9: Zeitlage tau8 des letzten Schlitzes

    def kopie(self):
        k = Kontext(len(self.n), getrennt=self.m is not None)
        for f in self.FELDER:
            setattr(k, f, getattr(self, f).copy())
        if self.m is not None:
            k.m, k.tau = self.m.copy(), self.tau.copy()
        return k


def _kontext_aus_c4(k2, ktx, verloren, km, sprung, tau8, mitteln):
    """Kopf „C4“ C4: m' und tau' in den Kontext aus k2 – nur wenn der Kontext ein (ktx) getrennt ist; sonst bleibt
    k2.m = k2.tau = None wie bis C3."""
    if getattr(ktx, "m", None) is None:
        return
    m_e = np.where(sprung, 0, km)
    k2.m = np.where(verloren, 0, np.minimum(m_e + 1, KTX_M_MAX) if mitteln else 1).astype(np.int64)
    k2.tau = np.array(tau8, dtype=np.int64)


ERGEBNIS_FELDER_C4 = """
  C4 (alle Formen) PUA, PUS (B,) zweite Rauschsumme;  km (B,) Zähler des Kanalmittels am Eingang (ktx.m bzw. ktx.n);
                   sprung (B,) Zeitlagewächter hat ausgelöst;  sh_k (B,) Gewichtsschiebung des Kanalmittels;
                   ktx.m, ktx.tau im Kontext aus (nur bei getrenntem Kontext ein, sonst None)
"""

ERGEBNIS_FELDER = """
  Eingangsteil     e (B, 14) Blockexponent je Fenster;  roh_r/roh_i (B, 64) Rohfenster R1 (gemischt mit ktx.dtheta);
                   X0r/X0i (B, 64) FFT-Ausgang Referenzsymbol;  Xr/Xi (B, 13, 64) FFT-Ausgang Datensymbole
  ng_ref_est       kor_r/kor_i Hälftenkorrelation c (exakt);  cm_r/cm_i Mantisse;  p_c Phase;  dtheta Frequenzwort des Schlitzes;
                   cf_r/cf_i, p_g, verloren (Grobaufsicht);  Y0r/Y0i (B, 44);  Hg_r/Hg_i (B, 22);  PG, PU;
                   ct_r/ct_i, p_t, tau8;  sh (Gewichtsschiebung);  p_d, dr_r/dr_i (Ausrichtung, 0 ohne Mittelung);
                   hg_r/hg_i (B, 22) gemittelt;  nn;  PH;  mh, mn, vn, wahl
  ng_wiener        Hgp_r/Hgp_i (B, 22);  Hp_r/Hp_i (B, 44);  H_r/H_i (B, 44);  gk (B, 44);  nh, SZ;  gs (B, 44)
  ng_eq            Yr/Yi (B, 13, 44);  z_r/z_i (B, 13, 44) alle Träger;  zelle_r/zelle_i (B, 520) Zellpuffer;
                   zp_r/zp_i (B, 13);  mu, s_m, SHL;  a0, b0, th (B, 13), w (B, 13), rest (B, 13), da, db, a, b,
                   phi (B, 13), c_r/c_i (B, 13);  PD, nd, R13, R182, zr_r/zr_i, S0_r/S0_i, S1_r/S1_i, g0_r/g0_i,
                   g1_r/g1_i, u_r/u_i (B, 13), d_r/d_i (B, 13), gamma (B, 13), Gamma (B, 13)
  ng_demap_ml      x, y (B, 520);  G (B, 520);  hx, hy (B, 520) harter Index;  soft (B, E) Reihenfolge e (sb_idx)
  Kontext          ktx (Kontext aus)
"""


# ---------------------------------------------------------------------------------------------------- Empfänger
def lade(sr, si, n0, symbole, dtheta):
    """E0: Fenster der Symbole laden wie hnap_rx_load (job_norm, job_mix_en, job_theta = 0, job_nref = n0).
    sr, si (B, L); symbole Liste; dtheta (B,) s32 → gemischte Fensterwerte (B, len(symbole), 64) s16, Blockexponent"""
    sy = np.asarray(symbole, dtype=np.int64)
    dn = SYM * sy[:, None] + (CP - RUECK) + np.arange(NFFT)[None, :]         # t − n0 je Fensterwert
    t = n0 + dn
    assert t.min() >= 0 and t.max() < sr.shape[1], "Fenster liegt nicht im Abtaststrom"
    ri, rq = sr[:, t], si[:, t]
    e = np.maximum(0, E_MAX - bl(np.bitwise_or.reduce(np.abs(ri) | np.abs(rq), axis=2)))
    th = (dtheta[:, None, None] * dn[None]) & M32
    yi, yq = v_mix_down(ri << e[..., None], rq << e[..., None], th)
    return yi, yq, e


def empfange(sr, si, n0, qm, ktx, par=FEST, mitteln=None, sh_max=2, gerade=1, komplex=1, bis="E3", form=0, maske=7,
             vorw=None, _fenster=None, tau_sprung=0):
    """Ein Schlitz. sr, si (B, L) s16; n0 Schlitzbeginn; ktx Kontext ein (wird nicht verändert).
    bis: "R8" (nur Referenzteil), "E1" oder "E3" (alles). Rückgabe: dict, Felder siehe ERGEBNIS_FELDER.
    mitteln: Vorgabe 1 bei Form 0, 0 bei Form 1 (UE-Kontext ohne Kanalmittelung, Naht §6.1).
    form = 1: Steuerbereich (Kopf „Form 1“), weiter in empfange_steuer (qm, gerade, komplex ohne Bedeutung).
    form = 2, 3: Systemblock, Anfrage (Kopf „Formen 2 und 3“), weiter in empfange_block (maske ohne Bedeutung).
    _fenster (intern): Symbole, die R4 lädt (Vorgabe alle 14; Form 1 nur [0]).
    tau_sprung (C4, Kopf „C4“): Zeitlagewächter in 1/8 Abtastwert, 0 = aus; wirkt nur mit Kontext(B, getrennt=True)."""
    if form == 1:
        return empfange_steuer(sr, si, n0, ktx, maske, par=par, mitteln=0 if mitteln is None else mitteln, sh_max=sh_max,
                               vorw=vorw, bis=bis, tau_sprung=tau_sprung)
    if form in (2, 3):
        return empfange_block(sr, si, n0, ktx, form, par=par, mitteln=0 if mitteln is None else mitteln, sh_max=sh_max,
                              vorw=vorw, bis=bis, tau_sprung=tau_sprung)
    assert form == 0, "Form %r gibt es nicht (0 Datenschlitz, 1 Steuerbereich, 2 Systemblock, 3 Anfrage)" % (form,)
    if mitteln is None:
        mitteln = 1
    assert qm in (2, 4, 6, 8) and 0 <= sh_max <= 3
    assert 0 <= int(tau_sprung) <= TAU_SPRUNG_MAX, "tau_sprung ist u4 (0 = aus)"
    sr = np.asarray(sr, dtype=np.int64)
    si = np.asarray(si, dtype=np.int64)
    assert np.abs(sr).max() <= 32768 and np.abs(si).max() <= 32768
    B = sr.shape[0]
    wy, wz, fg = par.w_y, par.w_z, par.f_g
    Z = {}
    anf = ktx.n == 0
    # ---------------------------------------------------------------- R1–R3 Rohfenster, Hälftenkorrelation, Ablage
    rr, ri_, e0 = lade(sr, si, n0, [0], ktx.dtheta)
    rr, ri_ = rr[:, 0], ri_[:, 0]
    cr, ci = cmulk(rr[:, 32:], ri_[:, 32:], rr[:, :32], ri_[:, :32])
    cr, ci = cr.sum(1), ci.sum(1)
    cmr, cmi = mant24(cr, ci)
    p_c, _ = v_vek(cmr, cmi)
    dtheta = np.where(anf, wrap(ktx.dtheta + (p_c << 9), 32), ktx.dtheta)
    nvor = np.maximum(ktx.n - 1, 0)
    shc = np.minimum(np.array(SHTAB)[nvor], sh_max)
    cfr = np.where(anf, 0, ktx.cfr + rshr(cmr - ktx.cfr, shc))
    cfi = np.where(anf, 0, ktx.cfi + rshr(cmi - ktx.cfi, shc))
    p_g, _ = v_vek(cfr, cfi)
    verloren = ~anf & (np.abs(p_g) > GROB_SCHWELLE)
    Z.update(roh_r=rr, roh_i=ri_, kor_r=cr, kor_i=ci, cm_r=cmr, cm_i=cmi, p_c=p_c, dtheta=dtheta, cf_r=cfr, cf_i=cfi,
             p_g=p_g, verloren=verloren)
    # ---------------------------------------------------------------- R4 alle 14 Fenster gemischt, FFT
    yi, yq, e = lade(sr, si, n0, list(range(NSYM)) if _fenster is None else list(_fenster), dtheta)
    assert (e[:, 0] == e0[:, 0]).all()
    Xr, Xi = v_fft64(yi, yq)
    eref = e[:, 0]
    Z.update(e=e, X0r=Xr[:, 0], X0i=Xi[:, 0], Xr=Xr[:, 1:], Xi=Xi[:, 1:])
    Y0r = sat(rshr(Xr[:, 0][:, BIN], par.sh_y), wy)
    Y0i = sat(rshr(Xi[:, 0][:, BIN], par.sh_y), wy)
    # ---------------------------------------------------------------- R5 Hg, Summen
    yr, yi_ = Y0r[:, GERADE_I], Y0i[:, GERADE_I]
    Hgr = rshr(REF_A * yr + REF_B * yi_, 1)
    Hgi = rshr(REF_A * yi_ - REF_B * yr, 1)
    PG = (yr * yr + yi_ * yi_).sum(1)
    PU = (Y0r[:, UNGERADE_I] ** 2 + Y0i[:, UNGERADE_I] ** 2).sum(1)
    # ---------------------------------------------------------------- R6 Zeitlage
    ctr, cti = cmulk(Hgr[:, PAAR + 1], Hgi[:, PAAR + 1], Hgr[:, PAAR], Hgi[:, PAAR])
    ctr, cti = ctr.sum(1), cti.sum(1)
    p_t, _ = v_vek(*mant24(ctr, cti))
    tau8 = -rshr(p_t, 10) - 16
    Z.update(Y0r=Y0r, Y0i=Y0i, Hg_r=Hgr, Hg_i=Hgi, PG=PG, PU=PU, ct_r=ctr, ct_i=cti, p_t=p_t, tau8=tau8)
    # ---------------------------------------------------------------- C4: zweite Rauschsumme (Kopf „C4“ C1)
    PUA = (Y0r[:, UNGERADE_AUSSEN_I] ** 2 + Y0i[:, UNGERADE_AUSSEN_I] ** 2).sum(1)
    PUS = usat(PUA + (PUA >> 2) + (PUA >> 3), W_NN)
    Z.update(PUA=PUA, PUS=PUS)
    # ---------------------------------------------------------------- K Kontextfilter (mit C4: Zähler m, Wächter)
    sh = np.minimum(np.array(SHTAB)[ktx.n], sh_max)
    m_ein = getattr(ktx, "m", None)                                       # None: Kontext ohne eigenen Zähler (bis C3)
    km = np.array(ktx.n if m_ein is None else m_ein, dtype=np.int64)       # Zähler des Kanalmittels am Eingang
    if m_ein is not None and tau_sprung > 0:
        sprung = (km > 0) & (np.abs(tau8 - ktx.tau) >= tau_sprung)
    else:
        sprung = np.zeros(B, dtype=bool)
    m_e = np.where(sprung, 0, km)
    sh_k = np.minimum(np.array(SHTAB)[m_e], sh_max)
    mit = (m_e > 0) if mitteln else np.zeros(B, dtype=bool)
    de = np.where(mit, eref - ktx.e, 0)
    hgAr = sat(schieb(ktx.hgr, -de[:, None]), wy)
    hgAi = sat(schieb(ktx.hgi, -de[:, None]), wy)
    lsh = np.maximum(2 * de, 0)                                       # Linksschieben sättigend (kein Überlauf in 64 bit)
    nnA = np.where(de > 0, np.where(ktx.nn > (((1 << W_NN) - 1) >> lsh), (1 << W_NN) - 1, ktx.nn << lsh),
                   rshr(ktx.nn, np.maximum(-2 * de, 0)))
    dsr, dsi = cmulk(Hgr, Hgi, hgAr, hgAi)
    p_d, _ = v_vek(*mant24(dsr.sum(1), dsi.sum(1)))
    p_d = np.where(mit, p_d, 0)
    drr, dri = v_rot(np.full(B, EINS), np.zeros(B, dtype=np.int64), p_d)
    pr_, pi_ = cmul(hgAr, hgAi, drr[:, None], dri[:, None])
    hgRr, hgRi = sat(rshr(pr_, F_DREH), wy), sat(rshr(pi_, F_DREH), wy)
    hgr = np.where(mit[:, None], hgRr + rshr(Hgr - hgRr, sh_k[:, None]), Hgr)
    hgi = np.where(mit[:, None], hgRi + rshr(Hgi - hgRi, sh_k[:, None]), Hgi)
    nn = np.where(mit, nnA + rshr(PU - nnA, sh_k), PU)
    Z.update(sh=sh, p_d=p_d, dr_r=np.where(mit, drr, 0), dr_i=np.where(mit, dri, 0), hg_r=hgr, hg_i=hgi, nn=nn)
    Z.update(km=km, sprung=sprung, sh_k=sh_k)
    # ---------------------------------------------------------------- R7 Matrixwahl
    PH = (hgr * hgr + hgi * hgi).sum(1)
    shm = np.maximum(0, bl(PH | nn) - 24)
    mh, mn = PH >> shm, nn >> shm
    vt = VT[sh_max if mitteln else 0][m_e]
    vn = (vt * mn) >> 9
    wahl = sum(((mh << 7) >= c * vn).astype(np.int64) for c in CW)
    Z.update(PH=PH, mh=mh, mn=mn, vn=vn, wahl=wahl)
    # ---------------------------------------------------------------- R8 Kanalfilter
    pr_, pi_ = cmul(hgr, hgi, W64_R[RAMPE_G], W64_I[RAMPE_G])
    Hgpr, Hgpi = sat(rshr(pr_, F_DREH), wy), sat(rshr(pi_, F_DREH), wy)
    V = v_tabelle(par.f_v, par.w_v)[wahl]                               # (B, 44, 22)
    Hpr = sat(rshr((V * Hgpr[:, None, :]).sum(2), par.f_v), wy)
    Hpi = sat(rshr((V * Hgpi[:, None, :]).sum(2), par.f_v), wy)
    pr_, pi_ = cmulk(Hpr, Hpi, W64_R[RAMPE_T], W64_I[RAMPE_T])
    Hr, Hi = sat(rshr(pr_, F_DREH), wy), sat(rshr(pi_, F_DREH), wy)
    gk = Hr * Hr + Hi * Hi
    nh = bl(np.bitwise_or.reduce(np.abs(Hr) | np.abs(Hi), axis=1))
    SZ = np.maximum(0, 2 * nh - par.n_z)
    gs = schieb(gk, (SZ - fg)[:, None])
    Z.update(Hgp_r=Hgpr, Hgp_i=Hgpi, Hp_r=Hpr, Hp_i=Hpi, H_r=Hr, H_i=Hi, gk=gk, nh=nh, SZ=SZ, gs=gs)
    if bis == "R8":
        return Z
    # ---------------------------------------------------------------- D1 Datensymbole
    d = (par.sh_y + e[:, 1:] - eref[:, None])[:, :, None]
    Yr = sat(schieb(Xr[:, 1:][:, :, BIN], d), wy)
    Yi = sat(schieb(Xi[:, 1:][:, :, BIN], d), wy)
    pr_, pi_ = cmulk(Yr, Yi, Hr[:, None, :], Hi[:, None, :])
    zr = sat(rshr(pr_, SZ[:, None, None]), wz)
    zi = sat(rshr(pi_, SZ[:, None, None]), wz)
    zpr = rshr((PIL[None] * zr[:, :, PILOT_I]).sum(2), 2)
    zpi = rshr((PIL[None] * zi[:, :, PILOT_I]).sum(2), 2)
    zer = zr[:, :, DATEN_I].reshape(B, ZELLEN)
    zei = zi[:, :, DATEN_I].reshape(B, ZELLEN)
    Z.update(Yr=Yr, Yi=Yi, z_r=zr, z_i=zi, zelle_r=zer, zelle_i=zei, zp_r=zpr, zp_i=zpi)
    # ---------------------------------------------------------------- E1 Skala
    kc, ke = (KC[qm], KE[qm]) if par.skala is None else skala_konst(qm, par.skala)
    NNc = np.maximum(np.maximum(nn, PH >> par.cap), 1)
    nb = bl(NNc)
    mu = np.where(nb > 24, NNc >> np.maximum(nb - 24, 0), NNc << np.maximum(24 - nb, 0))
    s_m = v_divu(np.full(B, kc), mu)
    SHL = np.clip(DIV_FRAC + ke + (nb - 24) + fg - SZ, 0, SHL_MAX)
    Z.update(mu=mu, s_m=s_m, SHL=SHL)
    # ---------------------------------------------------------------- E1 Phasengerade
    mi = np.arange(NDAT)[None, :]
    ar_, ai_ = cmulk(zpr[:, 1:], zpi[:, 1:], zpr[:, :-1], zpi[:, :-1])
    a0, _ = v_vek(*mant24(ar_.sum(1), ai_.sum(1)))
    br_, bi_ = v_rot(zpr, zpi, wrap(-a0[:, None] * mi, W_PH))
    b0, _ = v_vek(*mant24(br_.sum(1), bi_.sum(1)))
    th, w = v_vek(zpr, zpi)
    rest = wrap(th - b0[:, None] - a0[:, None] * mi, W_PH)
    if par.gewichtet:
        # Vergleichsfall (nicht RTL-Vorgabe): gewichtete Gerade mit auf w_q bit verkürzten Gewichten, exakte Division
        wq = (w >> np.maximum(0, bl(w.max(1)) - par.w_q)[:, None]).astype(np.float64)
        sw, swm, swmm = wq.sum(1), (wq * mi).sum(1), (wq * mi * mi).sum(1)
        swr, swmr = (wq * rest).sum(1), (wq * mi * rest).sum(1)
        det = np.maximum(sw * swmm - swm * swm, 1.0)
        da = np.floor((sw * swmr - swm * swr) / det + 0.5).astype(np.int64)
        db = np.floor((swmm * swr - swm * swmr) / det + 0.5).astype(np.int64)
    else:
        da = rshr(C182 * ((mi - 6) * rest).sum(1), 20)
        db = rshr(C13 * rest.sum(1), 16) - 6 * da
    a = wrap(a0 + da, W_PH)
    b = wrap(b0 + db, W_PH)
    if gerade:
        phi = wrap(b[:, None] + a[:, None] * mi, W_PH)
    else:
        pb, _ = v_vek(zpr.sum(1), zpi.sum(1))
        phi = np.repeat(pb[:, None], NDAT, axis=1)
    c_r, c_i = v_rot(np.full((B, NDAT), EINS), np.zeros((B, NDAT), dtype=np.int64), wrap(-phi, W_PH))
    Z.update(a0=a0, b0=b0, th=th, w=w, rest=rest, da=da, db=db, a=a, b=b, phi=phi, c_r=c_r, c_i=c_i)
    # ---------------------------------------------------------------- E1 komplexe Gerade
    PD = gs[:, PILOT_I].sum(1)
    nd = bl(np.maximum(PD, 1))
    mD = np.where(nd > 24, PD >> np.maximum(nd - 24, 0), PD << np.maximum(24 - nd, 0))     # FEST: PD < 2^19, nur <<
    R13 = usat(v_divu(np.full(B, N13), mD), 17)                 # u17; die Grenze greift nur bei PD = 0
    R182 = usat(v_divu(np.full(B, N182), mD), 17)
    pr_, pi_ = cmul(zpr, zpi, c_r, c_i)
    zrr, zri = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    S0r, S0i = zrr.sum(1), zri.sum(1)
    S1r, S1i = ((mi - 6) * zrr).sum(1), ((mi - 6) * zri).sum(1)
    g0r, g0i = sat(schieb(S0r * R13, nd + 1 - fg), W_DREH), sat(schieb(S0i * R13, nd + 1 - fg), W_DREH)
    g1r, g1i = sat(schieb(S1r * R182, nd + 5 - fg), W_DREH), sat(schieb(S1i * R182, nd + 5 - fg), W_DREH)
    ur = sat(g0r[:, None] + (mi - 6) * g1r[:, None], W_DREH)
    ui = sat(g0i[:, None] + (mi - 6) * g1i[:, None], W_DREH)
    if komplex:
        pr_, pi_ = cmulk(c_r, c_i, ur, ui)
        d_r, d_i = sat(rshr(pr_, F_DREH), W_DREH), sat(rshr(pi_, F_DREH), W_DREH)
        gamma = usat(rshr(ur * ur + ui * ui, F_DREH), W_DREH)
        p_u = np.zeros((B, NDAT), dtype=np.int64)
    else:
        # nur die Phase der komplexen Geraden: φ'_m = φ_m + arg(u_m), Betrag bleibt 1
        p_u, _ = v_vek(ur, ui)
        if par.p_roh:
            p_u = np.zeros((B, NDAT), dtype=np.int64)
        d_r, d_i = v_rot(np.full((B, NDAT), EINS), np.zeros((B, NDAT), dtype=np.int64), wrap(-(phi + p_u), W_PH))
        gamma = np.full((B, NDAT), EINS)
    Gamma = rshr(gamma * AQ[qm], F_DREH)
    Z.update(PD=PD, nd=nd, R13=R13, R182=R182, zr_r=zrr, zr_i=zri, S0_r=S0r, S0_i=S0i, S1_r=S1r, S1_i=S1i, g0_r=g0r,
             g0_i=g0i, g1_r=g1r, g1_i=g1i, u_r=ur, u_i=ui, p_u=p_u, d_r=d_r, d_i=d_i, gamma=gamma, Gamma=Gamma)
    # ---------------------------------------------------------------- Kontext aus
    k2 = Kontext(B)
    k2.n = np.where(verloren, 0, np.minimum(ktx.n + 1, KTX_N_MAX))
    k2.dtheta = np.where(verloren, 0, wrap(dtheta + rshr(a * KF68, 10 + sh), 32))
    # hg' = sat_WY(hg): hg reicht bis +2^17 (s19), der Kontext hält s(WY) – gleiche Stelle wie kout_hg in ng_ref_est.v
    k2.e, k2.nn, k2.cfr, k2.cfi = eref.copy(), nn, cfr, cfi
    k2.hgr, k2.hgi = sat(hgr, wy), sat(hgi, wy)
    _kontext_aus_c4(k2, ktx, verloren, km, sprung, tau8, mitteln)
    Z["ktx"] = k2
    if bis == "E1":
        return Z
    # ---------------------------------------------------------------- E2 Demapper
    pr_, pi_ = cmul(zer, zei, d_r[:, ZELLE_M], d_i[:, ZELLE_M])
    x, y = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    G = usat(rshr(gs[:, ZELLE_I] * Gamma[:, ZELLE_M], F_DREH), wz - 1)
    m_ax, L = qm // 2, 1 << (qm // 2)
    soft = np.empty((B, qm * ZELLEN), dtype=np.int64)
    hart = []
    tmax = 0
    for achse, v in enumerate((x, y)):
        vf = v << fg
        h = np.zeros(vf.shape, dtype=np.int64)
        for t in range(-(L // 2 - 1), L // 2):
            h += vf > 2 * t * G
        hart.append(h)
        for k in range(m_ax):
            T = TA[qm][h, k] * vf + 2 * TB[qm][h, k] * G
            tmax = max(tmax, int(np.abs(T).max()))
            q = np.clip(rshr(T * s_m[:, None], SHL[:, None]), -SOFT_MAX, SOFT_MAX)
            i = 2 * k + achse
            soft[:, i * ZELLEN:(i + 1) * ZELLEN] = q                    # Strombit i·520 + j
    if par.w_z == 18 and par.f_g == 2:
        assert tmax < (1 << 24), "T passt nicht in s25"
    Z.update(x=x, y=y, G=G, hx=hart[0], hy=hart[1], soft=soft)
    return Z


def pufferadresse(i, j):
    """Adresse des Softwerts von Bit i der Zelle j im Softwertpuffer (PUFFER_ADRESSE)"""
    return (i << 10) | j


def zellen_gleit(Z, par=FEST):
    """Entzerrte Zellen (B, 520) komplex und Signal-Rausch-Abstand je Zelle (linear) als Gleitkommazahlen – nur zur
    Auskunft (Fehlervektor, Messwerte), nicht Teil der Vorgabe."""
    g = Z["G"].astype(np.float64)
    g = np.maximum(g, 0.5)
    return (Z["x"] + 1j * Z["y"]) * float(1 << par.f_g) / g, None


def entzerrt(Z, qm, par=FEST):
    """entzerrte Zellen (B, 520) komplex, bezogen auf Zellenleistung 1 (für den Fehlervektor)"""
    g = np.maximum(Z["G"].astype(np.float64), 0.5) / float(1 << par.f_g) / QAM_A[qm]
    return (Z["x"] + 1j * Z["y"]) / g


def ablage_hz(dtheta):
    return np.asarray(dtheta, dtype=np.float64) * FS / 4294967296.0


# ---------------------------------------------------------------------------------------------------- Form 1 (Steuerbereich)
# Kopf „Form 1“. Formtafel: Form → (Lage der Blocksymbole in Symbolen ab dem Referenzsymbol, Pilotzeile je Blocksymbol).
# Form 2 (Systemblock, DL-SF0 50 … 58 hinter der Referenz 49) und 3 (RA-Anfrage, UL-SF0 54 … 57 hinter 53) nach
# einbau_plan_c.md §1.1 und c3_naht.md §2.2, §2.3: Blocksymbol n bei +1 + n mit der Pilotzeile n wie im Datenschlitz
# (seit C3.3 verbindlich); ihre Schätzer stehen unten im Abschnitt „Formen 2 und 3“ (fb_tafel, block_ab_d1).
FORMEN = {0: (tuple(range(1, NSYM)), tuple(range(NDAT))), 1: ((-2, -1, 1), (0, 1, 2)),
          2: (tuple(range(1, 10)), tuple(range(9))), 3: ((1, 2, 3, 4), (0, 1, 2, 3))}
F1_LAGE, F1_ZEILE = FORMEN[1]
F1_NSE = 3
F1_ZELLEN = F1_NSE * ND                           # 120
F1_TAU0, F1_TAU1 = 0.15, 0.03                     # Vorgabevarianz der Korrektur „wiener“ (einbau_plan_c §2.1 Nr. 5, C1.2)
F1_W_NQ = 29                                      # NQ22 = usat_29(…): damit DEN < 2^38 und alle Schiebungen ≤ 31
F1_ZELLE_M = np.repeat(np.arange(F1_NSE), ND)     # SE s je Zelle j
F1_ZELLE_I = np.tile(DATEN_I, F1_NSE)             # Trägerindex je Zelle j
_F1 = {}


def f1_tafel(maske, tau0=F1_TAU0, tau1=F1_TAU1):
    """Konstanten des Form-1-Schätzers für eine maske (1 … 7), Kopf „Form 1“ F2. → dict"""
    key = (int(maske), tau0, tau1)
    if key in _F1:
        return _F1[key]
    m = int(maske)
    assert 1 <= m <= 7, "maske 0 ist kein Auftrag (job_err)"
    sel = [s for s in range(F1_NSE) if (m >> s) & 1]
    N = len(sel)
    sl = sum(F1_LAGE[s] for s in sel)
    assert (6 * sl) % N == 0
    d6 = [6 * F1_LAGE[s] - (6 * sl) // N if s in sel else 0 for s in range(F1_NSE)]
    q2 = sum(v * v for v in d6)
    dq = [int(round(v * 65536 / 6.0)) for v in d6]
    assert all(abs(v * 65536 / 6.0 - round(v * 65536 / 6.0)) != 0.5 for v in d6)    # keine Halben: round eindeutig

    def cn_k(b):
        c = 22 - int(math.floor(math.log2(b)))
        cn = int(round(b * (1 << c)))
        if cn >= (1 << 23):
            c -= 1
            cn = int(round(b * (1 << c)))
        assert (1 << 22) <= cn < (1 << 23)
        return cn, 23 - c

    cn0, k0 = cn_k(5632.0 * tau0)
    cn1, k1 = cn_k(90112.0 * tau1 / 36.0)
    a0 = int(round(5632.0 * tau0 * N))
    a1 = int(round(5632.0 * tau1 * q2 / 36.0))
    # größte Schiebung nb − K (Nachstufe von ng_eq: 0 … 31; die kleinste ist ≥ 0 durch die Untergrenze von DEN): mit den
    # Vorgabe-τ hält W_NQ = 29; nur bei kleineren τ (Messvarianten) wird die Sättigung von NQ22 enger
    w_nq = F1_W_NQ
    while int(max(a0, a1) * ((1 << 19) - 1) + (((1 << w_nq) - 1) << 8)).bit_length() - min(k0, k1) > 31:
        w_nq -= 1
    assert k0 >= 1 and k1 >= 1 and (w_nq == F1_W_NQ or (tau0, tau1) != (F1_TAU0, F1_TAU1))
    t = dict(maske=m, N=N, sel=tuple(sel), d6=tuple(d6), q2=q2, dq=tuple(dq),
             p01=int((m & 3) == 3), p1r=int((m >> 1) & 1), pr2=int((m >> 2) & 1),
             a0=a0, a1=a1, cn0=cn0, k0=k0, cn1=cn1, k1=k1, tau0=tau0, tau1=tau1, w_nq=w_nq)
    _F1[key] = t
    return t


ERGEBNIS_FELDER_F1 = """
  wie Form 0 (R-Teil nur mit dem SREF-Fenster): roh_r/roh_i, kor_*, cm_*, p_c, dtheta, cf_*, p_g, verloren, X0r/X0i,
                   Y0r/Y0i, Hg_*, PG, PU, ct_*, p_t, tau8, sh, p_d, dr_*, hg_*, nn, PH, mh, mn, vn, wahl, Hgp_*, Hp_*,
                   H_r/H_i, gk, nh, SZ, gs
  form (1), maske, vorw (B,);  e (B, 4) Blockexponent SREF, SE0, SE1, SE2;  Xr/Xi (B, 3, 64) FFT-Ausgang der SE
  F1               Yr/Yi, z_r/z_i (B, 3, 44);  zelle_r/zelle_i (B, 120);  zp_r/zp_i (B, 3)
  F2               mu, s_m, SHL, PD, nd, AS_r, AS_i, a;  phi, c_r, c_i, zr_r, zr_i (B, 3);  S0_r, S0_i, S1_r, S1_i,
                   X0_r, X0_i, X1_r, X1_i, NQ22, DEN0, nb0, mD0, R0, DEN1, nb1, mD1, R1, G0_r, G0_i, G1_r, G1_i;
                   u_r, u_i, d_r, d_i, gamma, Gamma (B, 3)
  F3               x, y, G, hx, hy (B, 120);  soft (B, 240) Reihenfolge e = 2j + i
  F4               ktx (Kontext aus)
"""
F1_E1_FELDER = ["mu", "s_m", "SHL", "PD", "nd", "AS_r", "AS_i", "a", "S0_r", "S0_i", "S1_r", "S1_i", "X0_r", "X0_i",
                "X1_r", "X1_i", "NQ22", "DEN0", "nb0", "mD0", "R0", "DEN1", "nb1", "mD1", "R1", "G0_r", "G0_i", "G1_r",
                "G1_i"]


def _norm24(v, nb):
    """v (≥ 1) mit Bitlänge nb auf 24 bit: >> (nb − 24) abschneidend bzw. << (24 − nb)"""
    return np.where(nb > 24, v >> np.maximum(nb - 24, 0), v << np.maximum(24 - nb, 0))


def steuer_ab_d1(Xr, Xi, e_se, eref, H_r, H_i, gs, SZ, nn, PH, maske, vorw, par=FEST, tafel=None):
    """F1–F3 (Kopf „Form 1“) allein aus den Eingängen von ng_eq: FFT-Ausgang der drei SE-Fenster Xr/Xi (B, 3, 64),
    Blockexponenten e_se (B, 3), e_ref (B,), H (B, 44), gs (B, 44), SZ, nn, PH (B,), maske (Zahl 1 … 7), vorw (B,) 0/1.
    → dict mit den Feldern F1–F3 (ERGEBNIS_FELDER_F1)"""
    T = tafel or f1_tafel(maske)
    B = Xr.shape[0]
    wy, wz, fg = par.w_y, par.w_z, par.f_g
    vw = np.broadcast_to(np.asarray(vorw, dtype=np.int64), (B,)).copy()
    geh = np.array([(T["maske"] >> s) & 1 for s in range(F1_NSE)], dtype=bool)
    Z = {}
    # ---------------------------------------------------------------- F1 Blocksymbole
    d = (par.sh_y + e_se - eref[:, None])[:, :, None]
    Yr = sat(schieb(Xr[:, :, BIN], d), wy)
    Yi = sat(schieb(Xi[:, :, BIN], d), wy)
    pr_, pi_ = cmulk(Yr, Yi, H_r[:, None, :], H_i[:, None, :])
    zr = sat(rshr(pr_, SZ[:, None, None]), wz)
    zi = sat(rshr(pi_, SZ[:, None, None]), wz)
    pil = PIL[list(F1_ZEILE)]
    zpr = rshr((pil[None] * zr[:, :, PILOT_I]).sum(2), 2)
    zpi = rshr((pil[None] * zi[:, :, PILOT_I]).sum(2), 2)
    zer = zr[:, :, DATEN_I].reshape(B, F1_ZELLEN)
    zei = zi[:, :, DATEN_I].reshape(B, F1_ZELLEN)
    Z.update(Yr=Yr, Yi=Yi, z_r=zr, z_i=zi, zelle_r=zer, zelle_i=zei, zp_r=zpr, zp_i=zpi)
    # ---------------------------------------------------------------- F2.1 Skala (wie E1, Qm = 2)
    NNc = np.maximum(np.maximum(nn, PH >> par.cap), 1)
    nb = bl(NNc)
    mu = _norm24(NNc, nb)
    s_m = v_divu(np.full(B, KC[2]), mu)
    SHL = np.clip(DIV_FRAC + KE[2] + (nb - 24) + fg - SZ, 0, SHL_MAX)
    # ---------------------------------------------------------------- F2.2–3 PD, Steigung
    PD = gs[:, PILOT_I].sum(1)
    nd = bl(np.maximum(PD, 1))
    ASr = np.zeros(B, dtype=np.int64)
    ASi = np.zeros(B, dtype=np.int64)
    if T["p01"]:
        tr, ti = cmulk(zpr[:, 1], zpi[:, 1], zpr[:, 0], zpi[:, 0])
        ASr, ASi = ASr + 16 * tr, ASi + 16 * ti
    if T["p1r"]:
        ASr, ASi = ASr + PD * zpr[:, 1], ASi - PD * zpi[:, 1]
    if T["pr2"]:
        ASr, ASi = ASr + PD * zpr[:, 2], ASi + PD * zpi[:, 2]
    a, _ = v_vek(*mant24(ASr, ASi))
    Z.update(mu=mu, s_m=s_m, SHL=SHL, PD=PD, nd=nd, AS_r=ASr, AS_i=ASi, a=a)
    # ---------------------------------------------------------------- F2.4–6 Dreher, gedrehte Pilotsummen, Summen
    DQ = np.array(T["dq"], dtype=np.int64)
    D6 = np.array(T["d6"], dtype=np.int64)
    phi = np.where((vw[:, None] == 0) & geh[None, :], wrap(rshr(a[:, None] * DQ[None, :], 16), W_PH), 0)
    rr, ri = v_rot(np.full((B, F1_NSE), EINS), np.zeros((B, F1_NSE), dtype=np.int64), wrap(-phi, W_PH))
    c_r = np.where(geh[None, :], np.where(vw[:, None] == 1, EINS, rr), 0)
    c_i = np.where(geh[None, :], np.where(vw[:, None] == 1, 0, ri), 0)
    pr_, pi_ = cmul(zpr, zpi, c_r, c_i)
    zrr, zri = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    S0r, S0i = zrr.sum(1), zri.sum(1)
    S1r, S1i = (D6[None] * zrr).sum(1), (D6[None] * zri).sum(1)
    X0r = 16 * S0r - vw * T["N"] * PD
    X0i = 16 * S0i
    X1r, X1i = vw * S1r, vw * S1i
    # ---------------------------------------------------------------- F2.7–8 Divisionen, Gerade
    NQ22 = usat(schieb(nn, SZ - 2), T.get("w_nq", F1_W_NQ))
    DEN0 = np.maximum(T["a0"] * PD + vw * (NQ22 << 8), 1 << (T["k0"] - 1))
    DEN1 = np.maximum(T["a1"] * PD + vw * (NQ22 << 8), 1 << (T["k1"] - 1))
    nb0, nb1 = bl(DEN0), bl(DEN1)
    mD0, mD1 = _norm24(DEN0, nb0), _norm24(DEN1, nb1)
    R0 = v_divu(np.full(B, T["cn0"]), mD0)
    R1 = v_divu(np.full(B, T["cn1"]), mD1)
    assert R0.max() < (1 << 17) and R1.max() < (1 << 17)
    G0r, G0i = sat(rshr(X0r * R0, nb0 - T["k0"]), W_DREH), sat(rshr(X0i * R0, nb0 - T["k0"]), W_DREH)
    G1r, G1i = sat(rshr(X1r * R1, nb1 - T["k1"]), W_DREH), sat(rshr(X1i * R1, nb1 - T["k1"]), W_DREH)
    # ---------------------------------------------------------------- F2.9 Faktor je SE, Dreher d, Gewichte
    ur = np.where(vw[:, None] == 1, sat(EINS + G0r[:, None] + D6[None] * G1r[:, None], W_DREH), G0r[:, None])
    ui = np.where(vw[:, None] == 1, sat(G0i[:, None] + D6[None] * G1i[:, None], W_DREH), G0i[:, None])
    ur, ui = np.where(geh[None, :], ur, 0), np.where(geh[None, :], ui, 0)
    pr_, pi_ = cmulk(c_r, c_i, ur, ui)
    d_r, d_i = sat(rshr(pr_, F_DREH), W_DREH), sat(rshr(pi_, F_DREH), W_DREH)
    gamma = usat(rshr(ur * ur + ui * ui, F_DREH), W_DREH)
    Gamma = rshr(gamma * AQ[2], F_DREH)
    Z.update(phi=phi, c_r=c_r, c_i=c_i, zr_r=zrr, zr_i=zri, S0_r=S0r, S0_i=S0i, S1_r=S1r, S1_i=S1i, X0_r=X0r, X0_i=X0i,
             X1_r=X1r, X1_i=X1i, NQ22=NQ22, DEN0=DEN0, nb0=nb0, mD0=mD0, R0=R0, DEN1=DEN1, nb1=nb1, mD1=mD1, R1=R1,
             G0_r=G0r, G0_i=G0i, G1_r=G1r, G1_i=G1i, u_r=ur, u_i=ui, d_r=d_r, d_i=d_i, gamma=gamma, Gamma=Gamma)
    # ---------------------------------------------------------------- F3 Demapper (E2 mit Qm = 2)
    pr_, pi_ = cmul(zer, zei, d_r[:, F1_ZELLE_M], d_i[:, F1_ZELLE_M])
    x, y = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    G = usat(rshr(gs[:, F1_ZELLE_I] * Gamma[:, F1_ZELLE_M], F_DREH), wz - 1)
    soft = np.empty((B, 2 * F1_ZELLEN), dtype=np.int64)
    hart = []
    for achse, v in enumerate((x, y)):
        vf = v << fg
        h = (vf > 0).astype(np.int64)                                       # L = 2: t ∈ {0}
        hart.append(h)
        T_ = TA[2][h, 0] * vf + 2 * TB[2][h, 0] * G
        soft[:, achse::2] = np.clip(rshr(T_ * s_m[:, None], SHL[:, None]), -SOFT_MAX, SOFT_MAX)
    Z.update(x=x, y=y, G=G, hx=hart[0], hy=hart[1], soft=soft)
    return Z


def empfange_steuer(sr, si, n0, ktx, maske, par=FEST, mitteln=0, sh_max=2, vorw=None, bis="E3", tau_sprung=0):
    """Form 1 (Kopf „Form 1“): Steuerbereich mit der SREF bei n0, SE bei −2, −1, +1 Symbolen. ktx Kontext ein;
    maske 1 … 7 (gehörte SE); vorw None → ktx.n ≥ 1. bis "R8" | "E1" | "E3". tau_sprung: Zeitlagewächter (Kopf „C4“).
    → dict (ERGEBNIS_FELDER_F1)"""
    sr = np.asarray(sr, dtype=np.int64)
    si = np.asarray(si, dtype=np.int64)
    B = sr.shape[0]
    T = f1_tafel(maske)
    Z = empfange(sr, si, n0, 2, ktx, par=par, mitteln=mitteln, sh_max=sh_max, bis="R8", _fenster=[0],
                 tau_sprung=tau_sprung)
    vw = (ktx.n > 0) if vorw is None else np.broadcast_to(np.asarray(vorw, dtype=bool), (B,))
    Z.update(form=1, maske=T["maske"], vorw=vw.astype(np.int64))
    if bis == "R8":
        return Z
    yi, yq, e = lade(sr, si, n0, list(F1_LAGE), Z["dtheta"])
    Xr, Xi = v_fft64(yi, yq)
    eref = Z["e"][:, 0]
    Z.update(e=np.concatenate([Z["e"][:, :1], e], axis=1), Xr=Xr, Xi=Xi)
    Z.update(steuer_ab_d1(Xr, Xi, e, eref, Z["H_r"], Z["H_i"], Z["gs"], Z["SZ"], Z["nn"], Z["PH"], T["maske"],
                          Z["vorw"], par, T))
    # ---------------------------------------------------------------- F4 Kontext aus (wie Form 0, a aus F2)
    k2 = Kontext(B)
    verloren = Z["verloren"]
    k2.n = np.where(verloren, 0, np.minimum(ktx.n + 1, KTX_N_MAX))
    k2.dtheta = np.where(verloren, 0, wrap(Z["dtheta"] + rshr(Z["a"] * KF68, 10 + Z["sh"]), 32))
    k2.e, k2.nn, k2.cfr, k2.cfi = eref.copy(), Z["nn"], Z["cf_r"], Z["cf_i"]
    k2.hgr, k2.hgi = sat(Z["hg_r"], par.w_y), sat(Z["hg_i"], par.w_y)
    _kontext_aus_c4(k2, ktx, verloren, Z["km"], Z["sprung"], Z["tau8"], mitteln)
    Z["ktx"] = k2
    return Z


# ---------------------------------------------------------------------------------------------------- Formen 2 und 3
# Kopf „Formen 2 und 3“ (C3.3). Eigene Funktionen neben denen der Form 1, damit Form 0 und 1 Zeile für Zeile bleiben.
FB_FORMEN = (2, 3)                                # Form 2 Systemblock (N = 9), Form 3 Anfrage (N = 4)
FB_W_X0 = 25                                      # X0 = sat_25(…): Eingang A des Multiplizierers (G2-6)
_FB = {}


def fb_tafel(form, tau0=F1_TAU0, tau1=F1_TAU1):
    """Konstanten des Schätzers der Formen 2 und 3 (Kopf „Formen 2 und 3“ G2). → dict"""
    key = (int(form), tau0, tau1)
    if key in _FB:
        return _FB[key]
    assert form in FB_FORMEN, "fb_tafel nur für die Formen 2 und 3"
    lage, zeile = FORMEN[form]
    N = len(lage)
    assert lage == tuple(range(1, N + 1)) and zeile == tuple(range(N))
    d2 = [2 * n - (N - 1) for n in range(N)]
    d6 = [3 * v for v in d2]
    q2 = sum(v * v for v in d6)

    def cn_k(b):
        c = 22 - int(math.floor(math.log2(b)))
        cn = int(round(b * (1 << c)))
        if cn >= (1 << 23):
            c -= 1
            cn = int(round(b * (1 << c)))
        assert (1 << 22) <= cn < (1 << 23)
        return cn, 23 - c

    cn0, k0 = cn_k(5632.0 * tau0)
    cn1, k1 = cn_k(90112.0 * tau1 / 36.0)
    a0 = int(round(5632.0 * tau0 * N))
    a1 = int(round(5632.0 * tau1 * q2 / 36.0))
    w_nq = F1_W_NQ                                 # wie f1_tafel: größte Schiebung nb − K höchstens 31
    while int(max(a0, a1) * ((1 << 19) - 1) + (((1 << w_nq) - 1) << 8)).bit_length() - min(k0, k1) > 31:
        w_nq -= 1
    assert k0 >= 1 and k1 >= 1 and (w_nq == F1_W_NQ or (tau0, tau1) != (F1_TAU0, F1_TAU1))
    assert a0 < (1 << 16) and a1 < (1 << 16) and max(abs(v) for v in d6) < 128
    t = dict(form=int(form), N=N, lage=lage, zeile=zeile, d2=tuple(d2), d6=tuple(d6), q2=q2, a0=a0, a1=a1, cn0=cn0, k0=k0,
             cn1=cn1, k1=k1, tau0=tau0, tau1=tau1, w_nq=w_nq)
    _FB[key] = t
    return t


ERGEBNIS_FELDER_FB = """
  wie Form 1 (R-Teil nur mit dem Fenster des Referenzsymbols): roh_*, kor_*, cm_*, p_c, dtheta, cf_*, p_g, verloren,
                   X0r/X0i, Y0r/Y0i, Hg_*, PG, PU, ct_*, p_t, tau8, sh, p_d, dr_*, hg_*, nn, PH, mh, mn, vn, wahl, Hgp_*,
                   Hp_*, H_r/H_i, gk, nh, SZ, gs
  form (2, 3), vorw (B,);  e (B, N + 1) Blockexponent Referenz, Blocksymbol 0 … N − 1;  Xr/Xi (B, N, 64)
  G1               Yr/Yi, z_r/z_i (B, N, 44);  zelle_r/zelle_i (B, 40·N);  zp_r/zp_i (B, N)
  G2               mu, s_m, SHL, PD, nd, AS_r, AS_i, a;  phi, c_r, c_i, zr_r, zr_i (B, N);  S0_r, S0_i, S1_r, S1_i,
                   X0_r, X0_i, X1_r, X1_i, NQ22, DEN0, nb0, mD0, R0, DEN1, nb1, mD1, R1, G0_r, G0_i, G1_r, G1_i, x0_sat;
                   u_r, u_i, d_r, d_i, gamma, Gamma (B, N)
  G3               x, y, G, hx, hy (B, 40·N);  soft (B, 80·N) Reihenfolge e = 2j + i
  G4               ktx (Kontext aus)
"""
FB_E1_FELDER = F1_E1_FELDER + ["x0_sat"]


def kontext_vorw0(B):
    """Kontext „Vorwissen Ablage 0“ (Naht C3 §4.1, sj_vorw0 = 1): n = 1, dtheta = 0, cf = 0 – dieselbe Belegung wie nach
    dem Schreiben von NG_KTX. Damit rechnet der Auftrag Form 3 an der BS den Zweig „wiener“."""
    k = Kontext(B)
    k.n[:] = 1
    return k


def block_ab_d1(Xr, Xi, e_blk, eref, H_r, H_i, gs, SZ, nn, PH, form, vorw, par=FEST, tafel=None):
    """G1–G3 (Kopf „Formen 2 und 3“) allein aus den Eingängen von ng_eq: FFT-Ausgang der N Blockfenster Xr/Xi (B, N, 64),
    Blockexponenten e_blk (B, N), e_ref (B,), H (B, 44), gs (B, 44), SZ, nn, PH (B,), form 2 | 3, vorw (B,) 0/1.
    → dict mit den Feldern G1–G3 (ERGEBNIS_FELDER_FB)"""
    T = tafel or fb_tafel(form)
    N = T["N"]
    B = Xr.shape[0]
    assert Xr.shape[1] == N and e_blk.shape[1] == N
    wy, wz, fg = par.w_y, par.w_z, par.f_g
    vw = np.broadcast_to(np.asarray(vorw, dtype=np.int64), (B,)).copy()
    Z = {}
    # ---------------------------------------------------------------- G1 Blocksymbole
    d = (par.sh_y + e_blk - eref[:, None])[:, :, None]
    Yr = sat(schieb(Xr[:, :, BIN], d), wy)
    Yi = sat(schieb(Xi[:, :, BIN], d), wy)
    pr_, pi_ = cmulk(Yr, Yi, H_r[:, None, :], H_i[:, None, :])
    zr = sat(rshr(pr_, SZ[:, None, None]), wz)
    zi = sat(rshr(pi_, SZ[:, None, None]), wz)
    pil = PIL[list(T["zeile"])]
    zpr = rshr((pil[None] * zr[:, :, PILOT_I]).sum(2), 2)
    zpi = rshr((pil[None] * zi[:, :, PILOT_I]).sum(2), 2)
    zer = zr[:, :, DATEN_I].reshape(B, N * ND)
    zei = zi[:, :, DATEN_I].reshape(B, N * ND)
    Z.update(Yr=Yr, Yi=Yi, z_r=zr, z_i=zi, zelle_r=zer, zelle_i=zei, zp_r=zpr, zp_i=zpi)
    # ---------------------------------------------------------------- G2.1 Skala (wie E1, Qm = 2)
    NNc = np.maximum(np.maximum(nn, PH >> par.cap), 1)
    nb = bl(NNc)
    mu = _norm24(NNc, nb)
    s_m = v_divu(np.full(B, KC[2]), mu)
    SHL = np.clip(DIV_FRAC + KE[2] + (nb - 24) + fg - SZ, 0, SHL_MAX)
    # ---------------------------------------------------------------- G2.2–3 PD, Steigung (Referenz als Stützstelle)
    PD = gs[:, PILOT_I].sum(1)
    nd = bl(np.maximum(PD, 1))
    tr, ti = cmulk(zpr[:, 1:], zpi[:, 1:], zpr[:, :-1], zpi[:, :-1])
    ASr = PD * zpr[:, 0] + 16 * tr.sum(1)
    ASi = PD * zpi[:, 0] + 16 * ti.sum(1)
    a, _ = v_vek(*mant24(ASr, ASi))
    Z.update(mu=mu, s_m=s_m, SHL=SHL, PD=PD, nd=nd, AS_r=ASr, AS_i=ASi, a=a)
    # ---------------------------------------------------------------- G2.4–6 Dreher, gedrehte Pilotsummen, Summen
    D2 = np.array(T["d2"], dtype=np.int64)
    D6 = np.array(T["d6"], dtype=np.int64)
    phi = np.where(vw[:, None] == 0, wrap(rshr(a[:, None] * D2[None, :], 1), W_PH), 0)
    rr, ri = v_rot(np.full((B, N), EINS), np.zeros((B, N), dtype=np.int64), wrap(-phi, W_PH))
    c_r = np.where(vw[:, None] == 1, EINS, rr)
    c_i = np.where(vw[:, None] == 1, 0, ri)
    pr_, pi_ = cmul(zpr, zpi, c_r, c_i)
    zrr, zri = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    S0r, S0i = zrr.sum(1), zri.sum(1)
    S1r, S1i = (D6[None] * zrr).sum(1), (D6[None] * zri).sum(1)
    x0r_roh = 16 * S0r - vw * N * PD
    x0i_roh = 16 * S0i
    X0r, X0i = sat(x0r_roh, FB_W_X0), sat(x0i_roh, FB_W_X0)
    x0_sat = ((X0r != x0r_roh) | (X0i != x0i_roh)).astype(np.int64)
    X1r, X1i = vw * S1r, vw * S1i
    # ---------------------------------------------------------------- G2.7–8 Divisionen, Gerade
    NQ22 = usat(schieb(nn, SZ - 2), T.get("w_nq", F1_W_NQ))
    DEN0 = np.maximum(T["a0"] * PD + vw * (NQ22 << 8), 1 << (T["k0"] - 1))
    DEN1 = np.maximum(T["a1"] * PD + vw * (NQ22 << 8), 1 << (T["k1"] - 1))
    nb0, nb1 = bl(DEN0), bl(DEN1)
    mD0, mD1 = _norm24(DEN0, nb0), _norm24(DEN1, nb1)
    R0 = v_divu(np.full(B, T["cn0"]), mD0)
    R1 = v_divu(np.full(B, T["cn1"]), mD1)
    assert R0.max() < (1 << 17) and R1.max() < (1 << 17)
    assert (nb0 - T["k0"]).min() >= 0 and (nb0 - T["k0"]).max() <= 31 and (nb1 - T["k1"]).min() >= 0 and (nb1 - T["k1"]).max() <= 31
    G0r, G0i = sat(rshr(X0r * R0, nb0 - T["k0"]), W_DREH), sat(rshr(X0i * R0, nb0 - T["k0"]), W_DREH)
    G1r, G1i = sat(rshr(X1r * R1, nb1 - T["k1"]), W_DREH), sat(rshr(X1i * R1, nb1 - T["k1"]), W_DREH)
    # ---------------------------------------------------------------- G2.9 Faktor je Blocksymbol, Dreher d, Gewichte
    ur = np.where(vw[:, None] == 1, sat(EINS + G0r[:, None] + D6[None] * G1r[:, None], W_DREH), G0r[:, None])
    ui = np.where(vw[:, None] == 1, sat(G0i[:, None] + D6[None] * G1i[:, None], W_DREH), G0i[:, None])
    pr_, pi_ = cmulk(c_r, c_i, ur, ui)
    d_r, d_i = sat(rshr(pr_, F_DREH), W_DREH), sat(rshr(pi_, F_DREH), W_DREH)
    gamma = usat(rshr(ur * ur + ui * ui, F_DREH), W_DREH)
    Gamma = rshr(gamma * AQ[2], F_DREH)
    Z.update(phi=phi, c_r=c_r, c_i=c_i, zr_r=zrr, zr_i=zri, S0_r=S0r, S0_i=S0i, S1_r=S1r, S1_i=S1i, X0_r=X0r, X0_i=X0i,
             X1_r=X1r, X1_i=X1i, x0_sat=x0_sat, NQ22=NQ22, DEN0=DEN0, nb0=nb0, mD0=mD0, R0=R0, DEN1=DEN1, nb1=nb1, mD1=mD1,
             R1=R1, G0_r=G0r, G0_i=G0i, G1_r=G1r, G1_i=G1i, u_r=ur, u_i=ui, d_r=d_r, d_i=d_i, gamma=gamma, Gamma=Gamma)
    # ---------------------------------------------------------------- G3 Demapper (E2 mit Qm = 2)
    zm_ = np.repeat(np.arange(N), ND)                                       # Blocksymbol n je Zelle j
    zi_ = np.tile(DATEN_I, N)                                               # Trägerindex je Zelle j
    pr_, pi_ = cmul(zer, zei, d_r[:, zm_], d_i[:, zm_])
    x, y = sat(rshr(pr_, F_DREH), wz), sat(rshr(pi_, F_DREH), wz)
    G = usat(rshr(gs[:, zi_] * Gamma[:, zm_], F_DREH), wz - 1)
    soft = np.empty((B, 2 * N * ND), dtype=np.int64)
    hart = []
    for achse, v in enumerate((x, y)):
        vf = v << fg
        h = (vf > 0).astype(np.int64)                                       # L = 2: t ∈ {0}
        hart.append(h)
        T_ = TA[2][h, 0] * vf + 2 * TB[2][h, 0] * G
        soft[:, achse::2] = np.clip(rshr(T_ * s_m[:, None], SHL[:, None]), -SOFT_MAX, SOFT_MAX)
    Z.update(x=x, y=y, G=G, hx=hart[0], hy=hart[1], soft=soft)
    return Z


def empfange_block(sr, si, n0, ktx, form, par=FEST, mitteln=0, sh_max=2, vorw=None, bis="E3", tau_sprung=0):
    """Formen 2 und 3 (Kopf „Formen 2 und 3“): Referenzsymbol bei n0, N Blocksymbole bei +1 … +N Symbolen. ktx Kontext
    ein (wird nicht verändert); form 2 (Systemblock, N = 9) | 3 (Anfrage, N = 4); vorw None → ktx.n ≥ 1.
    bis "R8" | "E3". tau_sprung: Zeitlagewächter (Kopf „C4“). → dict (ERGEBNIS_FELDER_FB)"""
    sr = np.asarray(sr, dtype=np.int64)
    si = np.asarray(si, dtype=np.int64)
    B = sr.shape[0]
    T = fb_tafel(form)
    Z = empfange(sr, si, n0, 2, ktx, par=par, mitteln=mitteln, sh_max=sh_max, bis="R8", _fenster=[0],
                 tau_sprung=tau_sprung)
    vw = (ktx.n > 0) if vorw is None else np.broadcast_to(np.asarray(vorw, dtype=bool), (B,))
    Z.update(form=T["form"], vorw=vw.astype(np.int64))
    if bis == "R8":
        return Z
    yi, yq, e = lade(sr, si, n0, list(T["lage"]), Z["dtheta"])
    Xr, Xi = v_fft64(yi, yq)
    eref = Z["e"][:, 0]
    Z.update(e=np.concatenate([Z["e"][:, :1], e], axis=1), Xr=Xr, Xi=Xi)
    Z.update(block_ab_d1(Xr, Xi, e, eref, Z["H_r"], Z["H_i"], Z["gs"], Z["SZ"], Z["nn"], Z["PH"], T["form"], Z["vorw"],
                         par, T))
    # ---------------------------------------------------------------- G4 Kontext aus (wie F4, a aus G2-3)
    k2 = Kontext(B)
    verloren = Z["verloren"]
    k2.n = np.where(verloren, 0, np.minimum(ktx.n + 1, KTX_N_MAX))
    k2.dtheta = np.where(verloren, 0, wrap(Z["dtheta"] + rshr(Z["a"] * KF68, 10 + Z["sh"]), 32))
    k2.e, k2.nn, k2.cfr, k2.cfi = eref.copy(), Z["nn"], Z["cf_r"], Z["cf_i"]
    k2.hgr, k2.hgi = sat(Z["hg_r"], par.w_y), sat(Z["hg_i"], par.w_y)
    _kontext_aus_c4(k2, ktx, verloren, Z["km"], Z["sprung"], Z["tau8"], mitteln)
    Z["ktx"] = k2
    return Z


# ---------------------------------------------------------------------------------------------------- Sender
class Sender:
    def __init__(self, ausst=AUSSTEUERUNG):
        self.ausst = ausst
        self.einheit = einheit(ausst)
        self.map = {qm: mapper_tabelle(qm, ausst) for qm in (2, 4, 6, 8)}
        assert all(np.abs(t).max() < (1 << (W_ZELLE - 1)) for t in self.map.values())

    def zellen(self, qm, bits_f):
        """S1: bits_f (B, 520·Qm) in Sendereihenfolge → Zellen (B, 520) als (I, Q) s20.8"""
        b = np.asarray(bits_f, dtype=np.int64).reshape(bits_f.shape[0], ZELLEN, qm)
        wi = np.zeros(b.shape[:2], dtype=np.int64)
        wq = np.zeros(b.shape[:2], dtype=np.int64)
        for k in range(qm // 2):
            wi = (wi << 1) | b[:, :, 2 * k]
            wq = (wq << 1) | b[:, :, 2 * k + 1]
        return self.map[qm][wi], self.map[qm][wq]

    def raster(self, zi, zq):
        """S2: Zellen (B, 520) → IFFT-Eingang (B, 14, 64) je Komponente"""
        B = zi.shape[0]
        Xr = np.zeros((B, NSYM, NFFT), dtype=np.int64)
        Xi = np.zeros((B, NSYM, NFFT), dtype=np.int64)
        Xr[:, 0, BIN[GERADE_I]] = REF_A * self.einheit
        Xi[:, 0, BIN[GERADE_I]] = REF_B * self.einheit
        Xr[:, 1:, BIN[PILOT_I]] = PIL[None] * self.einheit
        Xr[:, 1:, BIN[DATEN_I]] = zi.reshape(B, NDAT, ND)
        Xi[:, 1:, BIN[DATEN_I]] = zq.reshape(B, NDAT, ND)
        return Xr, Xi

    @staticmethod
    def ifft(Xr, Xi):
        """S3: (…, 64) → Zeitwerte x[0 … 63] s27.8 (ohne Schutzzeit)"""
        return v_fft64(Xr, Xi, dw=W_IFFT, inverse=True, twf=TWF_TX)

    @staticmethod
    def fenster(xr, xi, begrenzen=True):
        """S4: x (B, P, 64) aufeinanderfolgende Symbolperioden (fehlende Symbole als Nullen übergeben) →
        s16-Strom (B, 68·P + 1) mit Fenster W1; der letzte Wert ist der Auslauf in die Folgeperiode.
        begrenzen = False: ohne die Sättigung auf s16 (nur zum Zählen der Sättigungen in der Messung)."""
        B, P = xr.shape[:2]
        idx = (np.arange(SYM) + NFFT - CP) % NFFT
        aus = []
        for x in (xr, xi):
            v = fx_trunc0(x[:, :, idx], F_ZELLE)                                   # (B, P, 68)
            vor = np.concatenate([np.zeros((B, 1), dtype=np.int64), x[:, :-1, 0]], axis=1)
            v[:, :, 0] = fx_trunc0(x[:, :, NFFT - CP] + vor, F_ZELLE + 1)
            ende = fx_trunc0(x[:, -1, 0], F_ZELLE + 1)
            v = np.concatenate([v.reshape(B, -1), ende[:, None]], axis=1)
            aus.append(sat(v, 16) if begrenzen else v)
        return aus[0], aus[1]

    @staticmethod
    def tiefpass(vr, vi, begrenzen=True):
        """S5: G33 über den s16-Strom (B, N) → (B, N + 32); Ausgang n gehört zum Eingang n − 16"""
        h = g33()
        aus = []
        for v in (vr, vi):
            acc = np.zeros((v.shape[0], v.shape[1] + N_G33 - 1), dtype=np.int64)
            for k in range(N_G33):
                acc[:, k:k + v.shape[1]] += h[k] * v
            acc = rshr(acc, F_G33)
            aus.append(sat(acc, 16) if begrenzen else acc)
        return aus[0], aus[1]

    def sende(self, qm, bits_f, tiefpass=True):
        """Ein Schlitz: bits_f (B, E) → dict(zelle_i/q, X_r/i, roh_r/i (B, 14, 64), vor_i/q (B, 953), nach_i/q (B, 985))"""
        zi, zq = self.zellen(qm, bits_f)
        Xr, Xi = self.raster(zi, zq)
        xr, xi = self.ifft(Xr, Xi)
        vr, vi = self.fenster(xr, xi)
        aus = dict(zelle_i=zi, zelle_q=zq, X_r=Xr, X_i=Xi, roh_r=xr, roh_i=xi, vor_i=vr, vor_q=vi)
        if tiefpass:
            aus["nach_i"], aus["nach_q"] = self.tiefpass(vr, vi)
        return aus


def fx_trunc0(v, n):
    """Division durch 2^n mit Abschneiden zur Null (wie fixed.trunc0)"""
    return np.where(v < 0, -((-v) >> n), v >> n)


# ---------------------------------------------------------------------------------------------------- LDPC-Anschluss
_KODE = {}


def kode(nr):
    if nr not in _KODE:
        _KODE[nr] = lf.Kode(nr)
    return _KODE[nr]


def dekodiere(nr, soft):
    """soft (B, E) in Reihenfolge e → (Nutzbits (B, k), Durchläufe, Merker) mit ldpc_fest.FEST, eine Sendung rv0"""
    kd = kode(nr)
    par = lf.FEST
    puf = kd.neuer_puffer(soft.shape[0], par)
    kd.addiere(puf, soft.astype(par.typ), 0, par)
    bits, its, merker, _ = kd.dekodiere(kd.start(puf, par), kd.maske([0]), par)
    return bits, its, merker


# ---------------------------------------------------------------------------------------------------- Selbstprüfung
def _gleit_schlitz(sl, r, komplex=True, Y=None):
    """Gleitkomma-Empfänger wie schlitz.Schlitz.empfange (phase_glatt = −1 bzw. None), aber mit allen
    Zwischenergebnissen – nur für die Selbstprüfung; die Gleichheit mit schlitz.py wird dort geprüft.
    Y (B, 14, 64) vorgegeben: Rechnung ab dem FFT-Ausgang (Prüfung der neuen Stufen ohne den NCO des Bestands)."""
    from schlitz import RAND
    B = r.shape[0]
    T, GE, UN, REF = sl.traeger, sl.gerade, sl.ungerade, sl.ref
    start = RAND - sl.rueck
    s0 = r[:, start + CP: start + CP + NFFT]
    c = np.sum(s0[:, 32:] * np.conj(s0[:, :32]), axis=1)
    eps = np.angle(c) / (2 * np.pi * 32)
    if Y is None:
        n = np.arange(r.shape[1])
        r = r * np.exp(-2j * np.pi * eps[:, None] * (n[None, :] - RAND))    # Phase 0 am Schlitzbeginn wie im Modell
        sym = r[:, start: start + NSYM * SYM].reshape(B, NSYM, SYM)[:, :, CP:]
        Y = np.fft.fft(sym, axis=2) / sl.skal
    Hg = Y[:, 0, GE % NFFT] / REF
    n0 = np.mean(np.abs(Y[:, 0, UN % NFFT]) ** 2, axis=1)
    nach = np.nonzero(np.diff(GE) == 2)[0]
    steig = np.angle(np.sum(Hg[:, nach + 1] * np.conj(Hg[:, nach]), axis=1)) / 2.0
    tau = -steig * NFFT / (2 * np.pi) - sl.rueck
    snr = 10 * np.log10(np.maximum(np.mean(np.abs(Hg) ** 2, axis=1) - n0 / 2.0, 1e-9) / n0)
    wahl = np.argmin(np.abs(snr[:, None] - np.array(sl.WIENER_DB)[None, :]), axis=1)
    H = np.empty((B, len(T)), dtype=np.complex128)
    for w in range(len(sl.W)):
        H[wahl == w] = Hg[wahl == w] @ sl.W[w].T
    z = np.sum(Y[:, 1:, sl.pilot % NFFT] * np.conj(H[:, None, sl.pi] * sl.pwert[None]), axis=2)
    a = np.angle(np.sum(z[:, 1:] * np.conj(z[:, :-1]), axis=1))
    m = np.arange(NSYM - 1)[None, :]
    b = np.angle(np.sum(z * np.exp(-1j * a[:, None] * m), axis=1))
    rest = np.angle(z * np.exp(-1j * (b[:, None] + a[:, None] * m)))
    w = np.abs(z)
    sw, swm, swmm = w.sum(1), (w * m).sum(1), (w * m * m).sum(1)
    swr, swmr = (w * rest).sum(1), (w * m * rest).sum(1)
    det = sw * swmm - swm ** 2
    a = a + (sw * swmr - swm * swr) / det
    b = b + (swmm * swr - swm * swmr) / det
    phase = b[:, None] + a[:, None] * m
    gm = np.exp(1j * phase)
    if komplex:
        gz = z * np.exp(-1j * phase) / np.sum(np.abs(H[:, sl.pi]) ** 2, axis=1)[:, None]
        mm = np.arange(NSYM - 1) - (NSYM - 2) / 2.0
        g0 = gz.mean(axis=1)
        g1 = (gz * mm[None, :]).sum(axis=1) / np.sum(mm ** 2)
        gm = gm * (g0[:, None] + g1[:, None] * mm[None, :])
    Hs = H[:, None, sl.di] * gm[:, :, None]
    g = np.abs(Hs) ** 2
    ent = (Y[:, 1:, sl.daten % NFFT] * np.conj(Hs) / g).reshape(B, -1)
    n0z = (n0[:, None, None] / g).reshape(B, -1)
    return dict(eps=eps, Y=Y, Hg=Hg, n0=n0, tau=tau, wahl=wahl, H=H, zp=z, a=a, b=b, phase=phase, gm=gm, ent=ent, n0z=n0z)


def strom_aus_gleit(r, pegel_db=0.0):
    """Gleitkomma-Empfangspuffer (B, L) mit Signalleistung 1 → ganze Zahlen s16 beim Pegel pegel_db gegen den
    Nennpegel (Effektivwert AUSSTEUERUNG), gerundet und auf s16 begrenzt"""
    g = AUSSTEUERUNG * 10 ** (pegel_db / 20.0)
    return (np.clip(np.round(r.real * g), -32768, 32767).astype(np.int64),
            np.clip(np.round(r.imag * g), -32768, 32767).astype(np.int64))


def _soft_gleit(nr, ent, n0z, faktor=None):
    """Softwerte der Gleitkomma-Kette in Reihenfolge e, quantisiert wie ldpc_fest mit derselben Skala wie das Modell
    (S·SKALA_FAKTOR; faktor = eigener Faktor) – für den Vergleich"""
    kd = kode(nr)
    f = SKALA_FAKTOR[kd.qm] if faktor is None else faktor
    par = lf.FEST if f == 1.0 else lf.Param(skala_faktor=f)
    llr = QAM(kd.qm).demoduliere(ent, 1.0) / np.repeat(n0z, kd.qm, axis=1).astype(np.float32)
    return kd.quantisiere(kd.entschachtle(llr), par).astype(np.int64)


def selbsttest():
    import random
    from hnap_fxp import ringbuf as fx_ringbuf
    from hnap_fxp import rx_frontend as fx_frontend
    from schlitz import RAND, kanal
    import nachfuehrung
    ok = True

    def melde(name, gut, text=""):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261127)
    rnd = random.Random(7)
    print("1  Grundbausteine gegen die Modelle des Bestands (fpga/model/hnap_fxp), bitgleich")
    n = 3000
    x = rng.integers(-(1 << 23), 1 << 23, n)
    y = rng.integers(-(1 << 23), 1 << 23, n)
    k = rng.integers(0, 24, n)
    x, y = x >> k, y >> k
    x[:6], y[:6] = [0, 1, -1, -(1 << 23), (1 << 23) - 1, 0], [0, 0, 0, -(1 << 23), 0, -5]
    ph, mag = v_vek(x, y)
    ref = [fx_cordic.vector(int(a), int(b)) for a, b in zip(x, y)]
    melde("CORDIC Vektor (%d Fälle)" % n, all(int(ph[i]) == ref[i][0] and int(mag[i]) == ref[i][1] for i in range(n)))
    w = rng.integers(-(1 << 17), 1 << 17, n)
    w[:4] = [-(1 << 17), (1 << 17) - 1, 1 << 16, -(1 << 16) - 1]
    xr, yr = v_rot(x, y, w)
    ref = [fx_cordic.rotate(int(a), int(b), int(c)) for a, b, c in zip(x, y, w)]
    melde("CORDIC Rotation (%d Fälle)" % n, all((int(xr[i]), int(yr[i])) == ref[i] for i in range(n)))
    a = rng.integers(0, 1 << 24, n)
    d = rng.integers(0, 1 << 24, n) >> rng.integers(0, 24, n)
    d[:3] = 0
    q = v_divu(a, d)
    melde("Teiler FRAC 17 (%d Fälle)" % n, all(int(q[i]) == fx_divu.divu(int(a[i]), int(d[i]), DIV_FRAC)[0] for i in range(n)))
    re = rng.integers(-(1 << 15), 1 << 15, (40, 64))
    im = rng.integers(-(1 << 15), 1 << 15, (40, 64))
    fr, fi = v_fft64(re, im)
    gl = all(fx_fft64.fft64([int(v) for v in re[i]], [int(v) for v in im[i]])[:2] == ([int(v) for v in fr[i]], [int(v) for v in fi[i]])
             for i in range(40))
    melde("FFT Empfang s24 (40 Blöcke)", gl)
    re = rng.integers(-(1 << 19), 1 << 19, (40, 64))
    im = rng.integers(-(1 << 19), 1 << 19, (40, 64))
    fr, fi = v_fft64(re, im, dw=W_IFFT, inverse=True, twf=TWF_TX)
    gl = all(fx_fft64.fft64([int(v) for v in re[i]], [int(v) for v in im[i]], W_IFFT, True, TWF_TX)[:2]
             == ([int(v) for v in fr[i]], [int(v) for v in fi[i]]) for i in range(40))
    melde("IFFT Sender s27, TWF 18 (40 Blöcke)", gl)
    # Fenster laden: Ringpuffer + rx_frontend.load_window (mit FFT) und nco.mix_down (Rohfenster)
    gl = True
    for fall in range(6):
        L = 1100
        amp = (30000, 9000, 700, 40, 3, 32768)[fall]
        sr = rng.integers(-amp, amp + 1, (1, L)).clip(-32768, 32767)
        si = rng.integers(-amp, amp + 1, (1, L)).clip(-32768, 32767)
        n0 = 60 + fall
        dth = np.array([rnd.randint(-(1 << 26), 1 << 26)])
        yi, yq, e = lade(sr, si, n0, list(range(NSYM)), dth)
        Xr, Xi = v_fft64(yi, yq)
        for s in range(NSYM):
            end = n0 + SYM * s + 65
            rb = fx_ringbuf.RingBuf()
            for t in range(end - 255, end + 1):
                rb.write(t, int(sr[0, t]), int(si[0, t]))
            f_r, f_i, ee, _ = fx_frontend.load_window(rb, end, (n0, 0, int(dth[0]), 0))
            gl &= ee == int(e[0, s]) and f_r == [int(v) for v in Xr[0, s]] and f_i == [int(v) for v in Xi[0, s]]
            if s == 0:
                wdw = rb.window(end, 64)
                for j in range(64):
                    t = end - 63 + j
                    gl &= fx_nco.mix_down(wdw[j][0] << ee, wdw[j][1] << ee, fx_nco.phase_at(0, int(dth[0]), t - n0)) == (int(yi[0, 0, j]), int(yq[0, 0, j]))
    melde("Fenster laden, mischen, FFT (6 Pegel × 14 Fenster) gegen ringbuf/rx_frontend/nco", gl)
    vt_ = v_tabelle(FEST.f_v, FEST.w_v)
    melde("Betrag der Matrix V (s%d, %d Bruchbits) und Punktsymmetrie" % (FEST.w_v, FEST.f_v),
          np.abs(vt_).max() < (1 << (FEST.w_v - 1)) and (vt_[:, 22:] == vt_[:, :22][:, ::-1, ::-1]).all(), "max |V| = %d" % np.abs(vt_).max())
    rompfad = os.path.join(HIER, "..", "rtl", "rom", "schlitz_v.hex")
    if os.path.exists(rompfad):
        rom = [int(z.split("//")[0], 16) for z in open(rompfad) if z.split("//")[0].strip()]
        soll = [int(v) & ((1 << FEST.w_v) - 1) for v in vt_[:, :22, :].reshape(-1)]
        melde("ng/rtl/rom/schlitz_v.hex gleich der Tabelle des Modells", rom == soll)

    print("2  rauschfrei: Festkomma-Sender → Festkomma-Empfänger → ldpc_fest, alle 15 Stufen (je 3 Blöcke)")
    snd = Sender()
    for nr in range(len(stufen.STUFEN)):
        kd = kode(nr)
        bits = rng.integers(0, 2, (3, kd.k), dtype=np.uint8)
        f = kd.sende_f(kd.kodiere(bits), 0)
        s = snd.sende(kd.qm, f)
        L = 16 + NSYM * SYM + 40
        sr = np.zeros((3, L + 40), dtype=np.int64)
        si = np.zeros((3, L + 40), dtype=np.int64)
        sr[:, 20:20 + s["nach_i"].shape[1]] = s["nach_i"]
        si[:, 20:20 + s["nach_q"].shape[1]] = s["nach_q"]
        Z = empfange(sr, si, 20 + 16, kd.qm, Kontext(3))
        dec, its, mk = dekodiere(nr, Z["soft"])
        fz = snd.zellen(kd.qm, f)
        soll = (fz[0] + 1j * fz[1]) / snd.einheit
        evm = 10 * np.log10(np.mean(np.abs(entzerrt(Z, kd.qm) - soll) ** 2))
        melde("Stufe %2d %-11s" % (nr, stufen.STUFEN[nr][2]), (dec == bits).all() and mk.all(),
              "Durchläufe %s, Fehlervektor %.1f dB, Ablage %+.1f Hz, tau8 %s, wahl %s" % (
                  its.tolist(), evm, float(ablage_hz(Z["dtheta"]).mean()), Z["tau8"].tolist(), Z["wahl"].tolist()))

    print("3  Zwischenergebnisse gegen schlitz.py (Gleitkomma), gleicher ganzzahliger Abtaststrom, 64 Blöcke je Fall")
    print("   a) ganze Kette, Satz FEST. Toleranzen: Ablage 0,5 Hz; Y, Hg, H relativ (Effektivwert) 3e-3 – begrenzt vom")
    print("      Sinus-ROM des vorhandenen NCO (1024 Stützstellen, Fehler um −57 dB); Rauschsumme: mittlere Abweichung")
    print("      ≤ 1e-3·Wurzel(n0·Zellenleistung); Zeitlage 0,2 Abtastwerte (Raster 1/8); Matrixwahl gleich; ab 16 dB: Zellen 5e-3")
    print("      (Zellen: Median über die Blöcke der relativen Abweichung je Block)")
    print("   b) ab dem FFT-Ausgang (Gleitkomma rechnet mit dem FFT-Ausgang des Modells), Satz BREIT (breite Worte,")
    print("      Phasengerade gewichtet wie schlitz.py). Toleranzen: Hg, H 1e-4, entzerrte Zellen 2e-4 relativ, Rauschsumme 1e-5,")
    print("      Phasengerade a, b 1e-4 rad, Softwerte: höchstens 0,5 %% verschieden, nie um mehr als 1")
    sl = _SL
    B = 64

    def rel(fest, gl_, fak):
        fak = np.reshape(fak, (-1,) + (1,) * (gl_.ndim - 1))
        return float(np.sqrt(np.mean(np.abs(fest * fak - gl_) ** 2) / np.mean(np.abs(gl_) ** 2)))

    def relm(fest, gl_):
        """Median über die Blöcke der relativen Abweichung je Block (unempfindlich gegen einzelne Blöcke, in denen
        beide Empfänger scheitern)"""
        return float(np.median(np.sqrt(np.mean(np.abs(fest - gl_) ** 2, axis=1) / np.mean(np.abs(gl_) ** 2, axis=1))))

    def dphi(fest, gl_):
        return float(np.max(np.abs(np.angle(np.exp(1j * (fest * 2 * np.pi / (1 << W_PH) - gl_))))))

    for nr, esn0, cfo, versatz in ((14, 40.0, 0.0, 0), (14, 30.0, 137.0, 0), (10, 30.0, -400.0, 1), (7, 30.0, 400.0, -2),
                                   (0, 30.0, 250.0, 2), (0, 2.0, -180.0, 0), (0, -2.0, 300.0, 0), (10, 16.0, 90.0, 0),
                                   (14, 23.0, -60.0, 0)):
        kd = kode(nr)
        q = QAM(kd.qm)
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        xz = q.moduliere(kd.sende_f(kd.kodiere(bits), 0))
        r, _ = kanal(sl.sende(xz), rng, esn0, versatz=versatz, cfo_hz=cfo, rueck=sl.rueck, n_seite=stufen.N_SEITE)
        # unter 10 dB 6 dB unter Nennpegel: sonst übersteuert das Rauschen den s16-Eingang und der vorhandene NCO
        # (Ausgang auf s16 begrenzt) verzerrt – das Gleitkomma-Vorbild begrenzt dort nicht
        sr, si = strom_aus_gleit(r, pegel_db=0.0 if esn0 >= 10 else -6.0)
        rg = sr + 1j * si
        gref = sl.empfange(rg, phase_glatt=-1)
        g = _gleit_schlitz(sl, rg)
        gleich = np.allclose(g["ent"], gref[0], rtol=1e-9, atol=1e-9) and np.allclose(g["n0z"], gref[1], rtol=1e-9)
        # a) ganze Kette
        Z = empfange(sr, si, RAND, kd.qm, Kontext(B))
        f = 2.0 ** (FEST.sh_y - Z["e"][:, 0].astype(np.float64)) / sl.skal                 # Festkomma-Y → Gleitkomma-Y
        einh = float(np.mean(np.abs(g["H"]) ** 2))                                          # Zellenleistung
        d_abl = float(np.max(np.abs(ablage_hz(Z["dtheta"]) - g["eps"] * FS)))
        d_y0 = rel(Z["Y0r"] + 1j * Z["Y0i"], g["Y"][:, 0, sl.traeger % NFFT], f)
        d_hg = rel(Z["Hg_r"] + 1j * Z["Hg_i"], g["Hg"], f)
        d_n0 = float(np.mean(Z["PU"] / 22.0 * f * f - g["n0"]) / np.sqrt(np.mean(g["n0"]) * einh))
        d_tau = float(np.max(np.abs(Z["tau8"] / 8.0 - g["tau"])))
        wg = bool((Z["wahl"] == g["wahl"]).all())
        d_h = rel(Z["H_r"] + 1j * Z["H_i"], g["H"], f)
        d_ent = relm(entzerrt(Z, kd.qm), g["ent"])
        ds = np.abs(Z["soft"] - _soft_gleit(nr, g["ent"], g["n0z"]))
        gut = (gleich and d_abl < 0.5 and d_y0 < 3e-3 and d_hg < 3e-3 and abs(d_n0) < 1e-3 and d_tau < 0.2 and wg and d_h < 3e-3
               and (esn0 < 16 or d_ent < 5e-3))
        melde("a) Stufe %2d %5.1f dB %+4.0f Hz Versatz %+d" % (nr, esn0, cfo, versatz), gut,
              "Ablage %.2f Hz, Y %.1e, Hg %.1e, Rauschzusatz %.1e, tau %.3f, Wahl %s, H %.1e, Zellen %.1e, Softwerte gleich"
              " %.1f %%, |Δ| ≤ 1: %.2f %%, max %d" % (d_abl, d_y0, d_hg, d_n0, d_tau, "gleich" if wg else "UNGLEICH", d_h, d_ent,
                                                    100 * (ds == 0).mean(), 100 * (ds <= 1).mean(), int(ds.max())))
        # b) ab dem FFT-Ausgang mit breiten Worten
        Z = empfange(sr, si, RAND, kd.qm, Kontext(B), par=BREIT)
        Xk = np.concatenate([(Z["X0r"] + 1j * Z["X0i"])[:, None, :], Z["Xr"] + 1j * Z["Xi"]], axis=1)
        Yg = Xk * (2.0 ** -Z["e"].astype(np.float64))[:, :, None] / sl.skal
        g = _gleit_schlitz(sl, rg, Y=Yg)
        f = 2.0 ** (BREIT.sh_y - Z["e"][:, 0].astype(np.float64)) / sl.skal
        d_hg = rel(Z["Hg_r"] + 1j * Z["Hg_i"], g["Hg"], f)
        d_n0 = float(np.max(np.abs(Z["PU"] / 22.0 * f * f / g["n0"] - 1)))
        d_tau = float(np.max(np.abs(Z["tau8"] / 8.0 - g["tau"])))
        wg = bool((Z["wahl"] == g["wahl"]).all())
        d_h = rel(Z["H_r"] + 1j * Z["H_i"], g["H"], f)
        d_a, d_b = dphi(Z["a"], g["a"]), dphi(Z["b"], g["b"])
        d_ent = relm(entzerrt(Z, kd.qm, BREIT), g["ent"])
        ds = np.abs(Z["soft"] - _soft_gleit(nr, g["ent"], g["n0z"]))
        gut = (d_hg < 1e-4 and d_n0 < 1e-5 and d_tau < 0.07 and wg and d_h < 1e-4 and d_a < 1e-4 and d_b < 1e-4 and d_ent < 2e-4
               and (ds != 0).mean() < 5e-3 and ds.max() <= 1)
        melde("b) Stufe %2d %5.1f dB %+4.0f Hz Versatz %+d" % (nr, esn0, cfo, versatz), gut,
              "Hg %.1e, Rauschsumme %.1e, tau %.3f, Wahl %s, H %.1e, a %.1e, b %.1e rad, Zellen %.1e, Softwerte gleich %.2f %%,"
              " max %d" % (d_hg, d_n0, d_tau, "gleich" if wg else "UNGLEICH", d_h, d_a, d_b, d_ent, 100 * (ds == 0).mean(), int(ds.max())))

    print("4  Nachführung gegen nachfuehrung.py, Gewichte 1, 1/2, 1/2, … (g_min = 1/2 ↔ sh_max = 1), 8 Schlitze, 32 Verbindungen,")
    print("   Pegel je Schlitz 0, −5, −9, +2 dB (der Blockexponent wechselt), reine Phasengerade ohne die Phase der komplexen Geraden")
    print("   (Param p_roh; nachfuehrung.py kennt die komplexe Gerade nicht). Toleranzen: Frequenz im Kontext 1 Hz (unter 16 dB: 10 Hz, dort wirkt gewichtet gegen ungewichtet),")
    print("   gemittelter Kanal 4e-3 relativ, Rauschsumme |Δ|/Wurzel(n0·Zellenleistung) ≤ 4e-3 (Mischterm mit dem NCO-Fehler),")
    print("   entzerrte Zellen 6e-3 (unter 16 dB: 3e-2; Median je Block), Schlitzzähler gleich, Blockfehler in denselben Blöcken")
    print("   (ohne komplexe Gerade verdirbt der Pegelsprung zwischen den Schlitzen die gemittelte Kanalamplitude: 64QAM scheitert")
    print("   dann in beiden Empfängern gleich – ein Grund mehr für die komplexe Gerade als Vorgabe)")
    B = 32
    roh = Param(p_roh=True)                    # komplex = 0 ohne die Phase der komplexen Geraden, wie nachfuehrung.py
    for nr, esn0, gerade in ((10, 30.0, True), (2, 30.0, False), (0, 6.0, True)):
        kd = kode(nr)
        q = QAM(kd.qm)
        kg = nachfuehrung.Kontext(B, len(sl.gerade))
        kf = Kontext(B)
        cfo = rng.uniform(-400.0, 400.0, B)
        gut, txt, nfehl = True, [], 0
        for t in range(8):
            bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
            xz = q.moduliere(kd.sende_f(kd.kodiere(bits), 0))
            r, _ = kanal(sl.sende(xz), rng, esn0, cfo_hz=cfo, rueck=sl.rueck, n_seite=stufen.N_SEITE)
            r = r * np.exp(2j * np.pi * rng.random(B))[:, None]
            sr, si = strom_aus_gleit(r, pegel_db=(0.0, -5.0, -9.0, 2.0)[t % 4])
            ent, n0z, _ = nachfuehrung.empfange(sl, sr + 1j * si, kg, kanal_mitteln=True, gerade=gerade, g_min=0.5)
            Z = empfange(sr, si, RAND, kd.qm, kf, par=roh, mitteln=1, sh_max=1, gerade=int(gerade), komplex=0)
            kf = Z["ktx"]
            f = 2.0 ** (roh.sh_y - kf.e.astype(np.float64)) / sl.skal
            d_f = float(np.max(np.abs(ablage_hz(kf.dtheta) - kg.df)))
            # nachfuehrung.py mischt mit Phase 0 am Pufferanfang, das Modell mit Phase 0 am Schlitzbeginn (RAND später)
            dreh = np.exp(-2j * np.pi * Z["dtheta"] / 4294967296.0 * RAND)
            d_hg = rel((kf.hgr + 1j * kf.hgi) * dreh[:, None], kg.hg, f)
            einh = float(np.mean(np.abs(kg.hg) ** 2))
            d_n0 = float(np.max(np.abs(kf.nn / 22.0 * f * f - kg.n0) / np.sqrt(kg.n0 * einh)))
            d_ent = relm(entzerrt(Z, kd.qm), ent)
            dec, _, _ = dekodiere(nr, Z["soft"])
            decg, _, _ = dekodiere(nr, _soft_gleit(nr, ent, n0z))
            fehl_f, fehl_g = (dec != bits).any(axis=1), (decg != bits).any(axis=1)
            hoch = esn0 >= 16
            gut &= (d_f < (1.0 if hoch else 10.0) and d_hg < 4e-3 and d_n0 < 4e-3 and (kf.n == kg.n).all() and (fehl_f == fehl_g).all()
                    and d_ent < (6e-3 if hoch else 3e-2))
            nfehl += int(fehl_f.sum())
            txt.append("%.2f/%.0e/%.0e/%.0e" % (d_f, d_hg, d_n0, d_ent))
        melde("Stufe %2d bei %.0f dB, %s" % (nr, esn0, "Gerade" if gerade else "nur Achsenabschnitt"), gut,
              "Blockfehler %d (in beiden Empfängern dieselben Blöcke); je Schlitz Frequenz Hz / Kanal / Rauschsumme / Zellen: " % nfehl + " ".join(txt))

    print("5  Zeitlage −2 … +2 Abtastwerte und Ablage ±400 Hz bei 30 dB, Stufen 0, 7, 10, 14, je 24 Blöcke ohne Vorwissen:")
    print("   fehlerfrei dekodiert, Zeitlage auf 0,3 Abtastwerte, Frequenz nach dem Schlitz auf 25 Hz")
    for nr in (0, 7, 10, 14):
        kd = kode(nr)
        q = QAM(kd.qm)
        gut, txt = True, []
        for versatz in (-2, -1, 0, 1, 2):
            for cfo in (-400.0, 400.0):
                bits = rng.integers(0, 2, (24, kd.k), dtype=np.uint8)
                xz = q.moduliere(kd.sende_f(kd.kodiere(bits), 0))
                r, _ = kanal(sl.sende(xz), rng, 30.0, versatz=versatz, cfo_hz=cfo, rueck=sl.rueck, n_seite=stufen.N_SEITE)
                sr, si = strom_aus_gleit(r)
                Z = empfange(sr, si, RAND, kd.qm, Kontext(24))
                dec, _, _ = dekodiere(nr, Z["soft"])
                d_t = float(np.max(np.abs(Z["tau8"] / 8.0 - versatz)))
                d_f = float(np.max(np.abs(ablage_hz(Z["ktx"].dtheta) - cfo)))
                gut &= (dec == bits).all() and d_t < 0.3 and d_f < 25.0
                txt.append((d_t, d_f))
        melde("Stufe %2d" % nr, gut, "größter Fehler Zeitlage %.2f Abtastwerte, Frequenz %.1f Hz (10 Fälle)" % (
            max(t[0] for t in txt), max(t[1] for t in txt)))

    print("6  Grobaufsicht: Kontext ab Schlitz 4 mit um 3765 Hz falscher Frequenz (Mehrdeutigkeit der Steigung), 16 Verbindungen,")
    print("   Stufe 2 bei 12 dB: jede Verbindung meldet genau einmal „verloren\", fängt neu an und rastet wieder ein")
    kd = kode(2)
    q = QAM(kd.qm)
    B = 16
    kf = Kontext(B)
    verl, zaehler, abl, fehler = [], [], [], []
    for t in range(12):
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        xz = q.moduliere(kd.sende_f(kd.kodiere(bits), 0))
        r, _ = kanal(sl.sende(xz), rng, 12.0, cfo_hz=150.0, rueck=sl.rueck, n_seite=stufen.N_SEITE)
        sr, si = strom_aus_gleit(r)
        if t == 4:
            kf.dtheta = wrap(kf.dtheta + int(round((1 << 32) / SYM)), 32)                  # +3765 Hz
        Z = empfange(sr, si, RAND, kd.qm, kf)
        kf = Z["ktx"]
        dec, _, _ = dekodiere(2, Z["soft"])
        verl.append(int(Z["verloren"].sum()))
        zaehler.append("%d-%d" % (kf.n.min(), kf.n.max()))
        abl.append(float(np.max(np.abs(ablage_hz(kf.dtheta) - 150.0))))
        fehler.append(int((dec != bits).any(axis=1).sum()))
    melde("Verlauf", sum(verl[:4]) == 0 and sum(verl) == B and abl[3] < 20 and abl[-1] < 20 and sum(fehler[:4]) == 0 and sum(fehler[-3:]) == 0,
          "verloren je Schlitz %s, Zähler danach %s, Blockfehler je Schlitz %s, Frequenzfehler am Ende %.1f Hz" % (verl, zaehler, fehler, abl[-1]))
    print("SELBSTTEST %s" % ("BESTANDEN" if ok else "NICHT BESTANDEN"))
    return ok


def tabelle():
    print("Festgelegte Wortbreiten (Param FEST): %s" % FEST.name())
    print("W_Y %d, SH_Y %d, V s%d.%d, W_Z %d, N_Z %d, F_G %d, CAP %d; Dreher s%d.%d; Softwert s%d; Kontext n u%d, nn u%d, cf s%d"
          % (FEST.w_y, FEST.sh_y, FEST.w_v, FEST.f_v, FEST.w_z, FEST.n_z, FEST.f_g, FEST.cap, W_DREH, F_DREH, W_SOFT, W_KTX_N, W_NN, W_CF))
    print("SHTAB %s; GROB_SCHWELLE %d; KF68 %d; C13 %d; C182 %d; N13 %d; N182 %d; CW %s" % (SHTAB, GROB_SCHWELLE, KF68, C13, C182, N13, N182, CW))
    print("VT[sh_max][n]:")
    for s in range(4):
        print("  sh_max %d: %s" % (s, VT[s].tolist()))
    for qm in (2, 4, 6, 8):
        print("Qm %d: A = %.6f, AQ = %d, KC = %d, KE = %d, S = %.4f, Mapper %s" % (qm, QAM_A[qm], AQ[qm], KC[qm], KE[qm], lf.SKALA6[qm], mapper_tabelle(qm).tolist()))
        print("   TA (harter Index × Bit): %s" % TA[qm].tolist())
        print("   TB: %s" % TB[qm].tolist())
    print("EINHEIT %d (Aussteuerung %d); G33: %s" % (einheit(), AUSSTEUERUNG, g33().tolist()))
    print("Pufferadresse: %s" % PUFFER_ADRESSE)
    print(ERGEBNIS_FELDER)
    print("Formen (Lage ab dem Referenzsymbol, Pilotzeile): %s" % FORMEN)
    print("Form 1: τ0 %g, τ1 %g, W_NQ %d; Schätzer je maske (N, D6, DQ, Paare p01/p1R/pR2, A0, A1, CN0/K0, CN1/K1):"
          % (F1_TAU0, F1_TAU1, F1_W_NQ))
    for m in range(1, 8):
        t = f1_tafel(m)
        print("  maske %d: %d, %s, %s, %d/%d/%d, %d, %d, %d/%d, %d/%d" % (m, t["N"], t["d6"], t["dq"], t["p01"], t["p1r"],
                                                                       t["pr2"], t["a0"], t["a1"], t["cn0"], t["k0"],
                                                                       t["cn1"], t["k1"]))
    print(ERGEBNIS_FELDER_F1)


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--tabelle" in sys.argv:
        tabelle()
    else:
        print(__doc__)
