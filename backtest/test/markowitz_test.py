import numpy as np

from markowitz import ledoit_wolf, max_sharpe


def test_dois_ativos_bate_com_solucao_analitica():
    mu = np.array([0.10, 0.06])
    cov = np.array([[0.04, 0.006], [0.006, 0.01]])
    rf = 0.02
    z = np.linalg.solve(cov, mu - rf)
    esperado = z / z.sum()                      # tangente sem restrições (interior)
    w = max_sharpe(mu, cov, rf=rf, w_max=1.0)
    assert np.allclose(w, esperado, atol=1e-4)


def test_restricoes_respeitadas():
    rng = np.random.default_rng(1)
    X = rng.normal(0.0005, 0.02, size=(60, 150)) + rng.normal(0, 0.003, size=(150,))
    cov = ledoit_wolf(X)
    assert np.all(np.linalg.eigvalsh(cov) > 0)  # positiva definida mesmo com T < N
    w = max_sharpe(X.mean(0), cov, rf=0.0003, w_max=0.10)
    assert abs(w.sum() - 1) < 1e-9
    assert w.min() >= 0 and w.max() <= 0.10 + 1e-6
