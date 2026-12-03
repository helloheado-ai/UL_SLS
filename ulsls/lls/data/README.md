# NR LDPC base graphs

`nr_bg1.csv` and `nr_bg2.csv` are the shift values V_ij of LDPC base graphs 1
and 2 of TS 38.212 Tables 5.3.2-2 and 5.3.2-3 (row index; column index; one
column per lifting-size set i_LS = 0..7).  The files are the CSV encoding of
those 3GPP tables distributed with NVIDIA Sionna (Apache License 2.0,
`sionna/phy/fec/ldpc/codes/5G_bg{1,2}.csv`, Sionna 2.2.1), copied unchanged.
The tests check the edge counts (316 and 197 non-zero entries) and the
dual-diagonal core of both graphs.
