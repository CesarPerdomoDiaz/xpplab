# Why do two SIR equilibria meet at a threshold?

The classic SIR model transfers people from susceptible to infectious to recovered. With equal birth and death rates, new susceptible individuals continually enter the population. This change allows a positive endemic equilibrium. We can locate the threshold in three ways by measuring early growth, solving the equilibrium equations and continuing the disease-free state with AUTO. The parameters below describe a mathematical example in arbitrary time units. [Compartmental modeling with demographic replacement](https://www.stat.cmu.edu/~kass/covid/SEIRmodelingINTRO.pdf)

[Download the SIR model](files/sir_demography.ode){ .md-button download="sir_demography.ode" }
[Download the notebook](files/sir_demography.ipynb){ .md-button download="sir_demography.ipynb" }

## Simulate both sides

Save the following extension of the classic SIR model as `sir_demography.ode`. The variables are population fractions. Here $\beta$ is the transmission coefficient, $\gamma$ is the recovery rate and $\mu$ is the birth and natural death rate. If the three fractions sum to one initially, $s+i+r=1$ throughout the run because its derivative is $\mu(1-s-i-r)$.

```ode
# sir_demography.ode
par beta=.5,gamma=.2,mu=.05
s'=mu*(1-s)-beta*s*i
i'=beta*s*i-(gamma+mu)*i
r'=gamma*i-mu*r
init s=.999,i=.001,r=0
@ meth=rungekutta,dt=.125,total=200
done
```

Open the file and plot `I` against time. With the default parameters the infectious fraction initially grows. Change $\beta$ to $0.125$ and run from the same initial conditions. The infectious fraction now falls.

```python
import numpy as np
import xpplab as xs

model = xs.load("sir_demography.ode")
low = model.run(beta=0.125)
high = model.run(beta=0.5)
print(low["i"][1] < low["i"][0], high["i"][1] > high["i"][0])
```

The sign changes because the infectious equation gives $\dot i/i=\beta s-(\gamma+\mu)$ whenever the infectious fraction is positive. At the disease-free equilibrium $s=1$, the growth rate becomes zero at $\beta=\gamma+\mu$. The dimensionless ratio $R_0=\beta/(\gamma+\mu)$ is therefore one at this point. [SIR with demographic turnover](https://www.stat.cmu.edu/~kass/covid/SEIRmodelingINTRO.pdf)

```python
gamma, mu = 0.2, 0.05
threshold = gamma + mu
growth = np.array([0.125, 0.5]) - threshold
print(threshold, growth)
```

The threshold is $0.25$, and the two linear growth rates are $-0.125$ and $+0.25$. An individual trajectory beginning at $s=0.999$ has a slightly different instantaneous rate. Compare its initial trend with the linear prediction.

## Find the equilibria

One solution is $(s,i,r)=(1,0,0)$ for every $\beta$. At a positive equilibrium, dividing the second equation by $i$ gives $s=(\gamma+\mu)/\beta$. Substitution in the first equation gives $i=\mu(1-s)/(\gamma+\mu)$. The third gives $r=\gamma i/\mu$. At $\beta=0.5$ the three fractions are $0.5$, $0.1$ and $0.4$. The following two initial guesses select different Newton roots at the same parameter.

```python
model.parameters["beta"] = 0.5
free = model.equilibrium({"s": 1.0, "i": 0.0, "r": 0.0})
endemic = model.equilibrium({"s": 0.49, "i": 0.11, "r": 0.4})
print([round(endemic[k], 4) for k in ("s", "i", "r")])
```

The endemic solution is attracting here. Verify this using the real parts of its eigenvalues. The disease-free solution has one positive eigenvalue at the same $\beta$. The remaining eigenvalues describe relaxation in the other directions.

```python
print(np.max(endemic.eigenvalues.real) < 0, np.max(free.eigenvalues.real) > 0)
```

## Continue the disease-free branch

Start AUTO at the disease-free equilibrium below threshold. As $\beta$ increases, AUTO follows that equilibrium through the stability change. A branch point is labelled `BP` in the diagram.

```python
model.parameters["beta"] = 0.125
model.initial_conditions["s"] = 1.0
model.initial_conditions["i"] = 0.0
model.initial_conditions["r"] = 0.0
curve = model.auto.equilibria("beta", ds=0.003, dsmax=0.01,
                              parmin=0.1, parmax=0.5, nmax=150,
                              epss=1e-8, epsl=1e-9, epsu=1e-9)
bp = curve.special("BP")[0]
print(round(bp.value, 5), round(bp.value / threshold, 5))
```

The branch point is at $\beta=0.25$ and $R_0=1$ to five decimal places. At this parameter the endemic formula gives exactly $(1,0,0)$. Below it, that algebraic branch has a negative infectious fraction. Above it, the two distinct equilibria exchange stability and the endemic branch has positive fractions. The explicit branches and the change in stability identify the transcritical bifurcation.

**Exercise.** Compute the threshold again with $\gamma=0.35$ and the same $\mu$. The new value is 0.40. At $\beta=0.5$ the endemic susceptible fraction is $0.80$. Check the equilibrium formula and repeat the AUTO run to see where the branch point moves.
