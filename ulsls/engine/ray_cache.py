"""Time evolution of the clustered channel with the static ray terms cached.

:func:`nrsls.propagation.fast_fading.channel_batch` evaluates every antenna,
polarisation and location term of every ray at each call, although only the
Doppler phase exp(j 2 pi r_rx . v t / lambda) depends on time.  When the
channel is refreshed every slot (coverage mode, two-slot schemes) that is
over 80 % of the run time.  :class:`RayCache` computes the static terms once
per drop and applies only the Doppler phases per time instant; it returns
the same H as ``channel_batch`` to single precision (tested).

Memory: links x clusters x 20 rays x UE ports x gNB ports complex64 numbers
(about 70 MB for 5130 links and 1 x 4 ports), so it suits small arrays.
"""

from __future__ import annotations

import numpy as np

from nrdlsim.channel_models import _dir_cosines, element_field, rotation_matrix, to_local_angles
from nrsls.propagation.clusters import N_RAYS
from nrsls.propagation.fast_fading import (_SUB1, _SUB2, _SUB3, _subarray_factor,
                                           _tx_scalar_and_slants, bs_response,
                                           ue_port_layout, ue_response)

_ORDER = np.concatenate([_SUB1, _SUB2, _SUB3])              # rays by sub-cluster
_STARTS = np.array([0, _SUB1.size, _SUB1.size + _SUB2.size])


class RayCache:
    """H[l, f, u, s] of the links of ``cl`` (same arguments as
    ``channel_batch``) as a function of time."""

    def __init__(self, cl, bearing_deg, bs_cfg, ue, freqs_hz, velocity_mps,
                 wavelength_m, d3d_m):
        bearing = np.asarray(bearing_deg, float)
        self.n_links = n_links = len(bearing)
        self.f = f = np.asarray(freqs_hz, float)
        v = np.asarray(velocity_mps, float).reshape(n_links, 3)
        pos_u, sl_u = ue_port_layout(ue)
        self.n_u = len(sl_u)
        rays = lambda x: x[:, :, _ORDER]                       # noqa: E731
        az, zen = rays(cl.aod).astype(np.float32), rays(cl.zod).astype(np.float32)
        a_t, a_p = _tx_terms(cl, bearing, bs_cfg, az, zen, rays)
        aoa, zoa = rays(cl.aoa).astype(np.float32), rays(cl.zoa).astype(np.float32)
        r_rx = _dir_cosines(aoa, zoa)
        if cl.ue_bearing_deg is None:
            loc_u = np.exp(2j * np.pi * (r_rx @ pos_u.T))
        else:
            rot = cl.ue_bearing_deg.astype(np.float32)[:, None, None]
            loc_u = np.exp(2j * np.pi * (_dir_cosines(aoa - rot, zoa) @ pos_u.T))
        # Doppler shift of every ray [Hz]
        self.fd = np.einsum("lnmi,li->lnm", r_rx, v) / wavelength_m
        pw = np.where(cl.valid, cl.power, 0.0)
        if cl.gain is not None:
            pw = pw * cl.gain
        w = np.sqrt(pw / N_RAYS)[..., None, None] * loc_u
        pol = (np.cos(sl_u)[:, None] * a_t[..., None, :]
               + np.sin(sl_u)[:, None] * a_p[..., None, :])           # (L, N, M, U, S)
        scale = 1 / np.sqrt(cl.k_r + 1)
        coef = w[..., None] * pol * scale[:, None, None, None, None]
        self.n_s = pol.shape[-1]
        self.coef = coef.reshape(az.shape + (-1,)).astype(np.complex64)
        # delays of the sub-clusters: only the two strongest clusters split
        p = np.where(cl.valid, cl.power, -1.0)
        strongest = np.argsort(p, axis=1)[:, ::-1][:, :2]
        is_strong = np.zeros(cl.valid.shape, bool)
        np.put_along_axis(is_strong, strongest, True, axis=1)
        tau = (cl.delay_s[..., None] + is_strong[..., None] * np.arange(3)
               * 1.28 * cl.c_ds_s[:, None, None])
        self.ph = np.exp(-2j * np.pi * f[None, :, None]
                         * tau.reshape(n_links, 1, -1)).astype(np.complex64)
        self._los(cl, bearing, bs_cfg, ue, v, wavelength_m, d3d_m)
        self.port_gain = (None if cl.port_gain is None
                          else np.sqrt(cl.port_gain)[:, None, :, None])

    def _los(self, cl, bearing, bs_cfg, ue, v, wavelength_m, d3d_m):
        self.los = np.nonzero(cl.k_r > 0)[0]
        self.h_los = np.zeros((self.los.size, 1, self.n_u, self.n_s), complex)
        self.fd_los = np.zeros(self.los.size)
        for i, l in enumerate(self.los):
            txl = bs_response(bs_cfg, bearing[l], np.array(cl.los_aod[l]),
                              np.array(cl.los_zod[l]))
            rxl = ue_response(ue, np.array(cl.los_aoa[l]), np.array(cl.los_zoa[l]),
                              None if cl.ue_bearing_deg is None else cl.ue_bearing_deg[l])
            hl = np.einsum("ua,sa->us", rxl, np.stack([txl[..., 0], -txl[..., 1]], -1))
            if cl.los_gain is not None:
                hl = hl * np.sqrt(cl.los_gain[l])
            k = cl.k_r[l]
            self.h_los[i, 0] = (np.sqrt(k / (k + 1)) * hl
                                * np.exp(-2j * np.pi * d3d_m[l] / wavelength_m))
            self.fd_los[i] = _dir_cosines(cl.los_aoa[l], cl.los_zoa[l]) @ v[l] / wavelength_m

    def at(self, t_s: float) -> np.ndarray:
        """H (L, F, U, S) at time ``t_s``, complex64."""
        turns = self.fd * t_s
        ang = (2 * np.pi * (turns - np.rint(turns))).astype(np.float32)
        dop = np.empty(ang.shape, np.complex64)
        dop.real, dop.imag = np.cos(ang), np.sin(ang)
        c3 = np.add.reduceat(self.coef * dop[..., None], _STARTS, axis=2)
        h = (self.ph @ c3.reshape(self.n_links, -1, self.n_u * self.n_s)
             ).reshape(self.n_links, self.f.size, self.n_u, self.n_s)
        if self.los.size:
            h[self.los] += (self.h_los * np.exp(2j * np.pi * self.fd_los * t_s)
                            [:, None, None, None]).astype(np.complex64)
        if self.port_gain is not None:
            h = (h * self.port_gain).astype(np.complex64)
        return h


def _tx_terms(cl, bearing, bs_cfg, az, zen, rays):
    """Per-ray tx field of every gNB port through the polarisation matrix:
    (A_theta, A_phi), each (L, N, M, S); see ``channel_batch``."""
    k_v, l_h = bs_cfg.M // bs_cfg.Mp, bs_cfg.N // bs_cfg.Np
    slants = np.deg2rad([45.0, -45.0]) if bs_cfg.P == 2 else np.array([0.0])
    tilt = bs_cfg.mechanical_downtilt_deg
    if tilt == 0.0:
        scal = _tx_scalar_and_slants(bs_cfg, bearing, az, zen)
        f_pol = [(scal * np.cos(z), scal * np.sin(z)) for z in slants]
    else:
        f_pol = [[np.empty(az.shape, complex), np.empty(az.shape, complex)]
                 for _ in slants]
        for b in np.unique(bearing):
            m = bearing == b
            R = rotation_matrix(b, tilt, 0.0)
            F, _ = element_field(az[m], zen[m], slants, R, bs_cfg.pattern,
                                 bs_cfg.max_gain_dbi, bs_cfg.hpbw_deg,
                                 bs_cfg.front_back_db)
            az_l, zen_l = to_local_angles(az[m], zen[m], R)
            af = _subarray_factor(bs_cfg, az_l, zen_l)
            for i in range(len(slants)):
                f_pol[i][0][m] = F[..., i, 0] * af
                f_pol[i][1][m] = F[..., i, 1] * af
    rot = np.stack([rotation_matrix(b, tilt, 0.0) for b in bearing])
    r_loc = np.einsum("lnmi,lij->lnmj", _dir_cosines(az, zen), rot)
    eh = np.exp(2j * np.pi * r_loc[..., 1:2] * (np.arange(bs_cfg.Np) * l_h * bs_cfg.dH))
    ev = np.exp(2j * np.pi * r_loc[..., 2:3] * (np.arange(bs_cfg.Mp) * k_v * bs_cfg.dV))
    loc = (eh[..., :, None] * ev[..., None, :]).reshape(az.shape + (-1,))
    e = np.exp(1j * rays(cl.phase).astype(np.float32))
    ik = 1 / np.sqrt(rays(cl.kappa).astype(np.float32))
    a_t = [(e[..., 0] * ft + ik * e[..., 1] * fp)[..., None] * loc for ft, fp in f_pol]
    a_p = [(ik * e[..., 2] * ft + e[..., 3] * fp)[..., None] * loc for ft, fp in f_pol]
    return np.concatenate(a_t, -1), np.concatenate(a_p, -1)
