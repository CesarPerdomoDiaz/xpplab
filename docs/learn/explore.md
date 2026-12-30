---
hide:
  - toc
---

# Will the fish population recover?

A storm leaves a lake with **30%** of the fish it can support. Fishing
continues at a fixed quota of **20% of the lake's capacity per unit of
time**. Can the fish replace that catch?

Write $x$ for the fraction of the lake's capacity occupied by fish and
$h$ for the quota. The stock grows at rate $x(1-x)$ before fishing.
Subtract the catch to get the rate of change.

$$
\frac{dx}{dt} = x(1-x)-h
$$

## Predict the direction { #experiment }

Choose an answer to reveal both graphs. Then move a slider to see what
changes. Use the arrow keys to take steps of 0.01.

<link rel="stylesheet" href="../files/harvest.css">

<section class="xl-harvest" data-harvest hidden lang="en" aria-label="Harvest experiment">
  <div data-sliders>
    <label>Initial stock <i>x</i>₀ <span data-stock aria-hidden="true"></span>
      <input type="range" min="0.01" max="1" step="0.01" value="0.30" name="stock">
    </label>
    <label>Harvest quota <i>h</i> <span data-quota aria-hidden="true"></span>
      <input type="range" min="0" max="0.30" step="0.01" value="0.20" name="quota">
    </label>
  </div>
  <p id="fish-question"><strong>How does the population change at first?</strong></p>
  <div data-choices role="group" aria-labelledby="fish-question">
    <button type="button" data-guess="1">It grows</button>
    <button type="button" data-guess="0">It stays constant</button>
    <button type="button" data-guess="-1">It shrinks</button>
    <button type="button" data-reset>Reset</button>
  </div>
  <p role="status" aria-atomic="true"></p>
  <div data-answer hidden>
    <div data-graphs>
      <figure>
        <figcaption id="fish-branch">Equilibria at each quota</figcaption>
        <svg data-branch role="img" aria-labelledby="fish-branch" aria-describedby="fish-key" viewBox="0 0 310 214"></svg>
      </figure>
      <figure>
        <figcaption id="fish-series">Population over time</figcaption>
        <svg data-series role="img" aria-labelledby="fish-series" aria-describedby="fish-key" viewBox="0 0 310 214"></svg>
      </figure>
    </div>
    <p id="fish-key" class="key">The square marks your starting point. On the first graph the dotted line selects your quota. Circles mark equilibria. The solid branch attracts and the dashed branch repels. The second graph follows the exact solution for up to 30 time units, stopping if the stock reaches zero.</p>
  </div>
</section>
<script type="module" src="../files/harvest.mjs"></script>

## Why one percentage point matters

At $x=0.30$ the growth rate is $0.30 \times 0.70=0.21$.
Keep this starting population and try three quotas.

| Quota $h$ | Initial rate | What happens? |
| ---: | ---: | --- |
| 0.20 | +0.01 | The stock grows towards 0.7236. |
| 0.21 | 0 | It stays at 0.30 if it starts exactly there. |
| 0.22 | −0.01 | The stock reaches zero at $t\approx 5.52$. |

At $h=0.21$, compare starting at **0.29** and **0.31**. The first
population falls and the second grows. Both move away from 0.30. This is
an **unstable equilibrium**. Now try 0.69 and 0.71. Both approach 0.70,
a **stable equilibrium**. An equilibrium tells you where the stock can
stay. Stability tells you what happens after a small disturbance.

## Find the fold

An equilibrium requires $x(1-x)=h$. The first graph plots all such
points. To see why the branches meet, complete the square.

$$
\frac{dx}{dt} = \left(\frac14-h\right)-\left(x-\frac12\right)^2
$$

1. Set the stock to **0.70**. Raise the quota towards **0.25**. The two
   roots $x_\pm=0.5\pm\sqrt{0.25-h}$ approach each other.
2. At **0.25** they meet at 0.50. The rate is negative everywhere else.
   The stock can approach 0.50 from above. Start just below 0.50 and it
   moves away. This one-sided attraction occurs at a **fold**, also
   called a saddle-node bifurcation.
3. Start again at **0.70** with a quota of **0.26**. Around $t=10$ the
   curve looks almost flat. Follow it to $t\approx24.81$. What would a
   shorter observation have missed?

The model assumes a fixed catch even when fish become scarce. At zero
that assumption breaks down. A negative value has no biological meaning.

## Check the time series in XPP Lab

[Download fish.ode](worked/fish/fish.ode){ .md-button download="fish.ode" }
[Open the simulation lab](../lab/index.md){ .md-button .md-button--primary }

1. Choose **Local .ode file or source**. Open the downloaded file. Its
   default starting stock is 0.5. Change the initial line to `init x=0.30`
   and leave `par h=0.2` in place.
2. Select **Inspect model**, **Apply file settings**, then **Run simulation**.
3. Choose **Export CSV** and find the row near $t=10$. Expect
   $x\approx0.64753$. Compare with the graph at $t=30$, where
   $x\approx0.72359$.

## Trace the branches with AUTO

Open [your scalar model](../lab/continuation.md?lesson=scalar) and replace
the example with these four lines. The scalar editor accepts `a` as a
parameter name, so `a` represents the quota $h$ here.

```ode
par a=0.21
x'=x*(1-x)-a
init x=0.70
done
```

Press **Continue equilibria**. Select **LP** on the diagram. Compare its
coordinates with the fold at $a=0.25$, $x=0.50$. AUTO follows both branches,
including the unstable states that a disturbed population leaves behind.

[Explore the ecology examples](ecology.md#example-1-the-harvested-population)
or [download the Python notebook](worked/fish/fish.ipynb){ download="fish.ipynb" }.
Try the [growth model without fishing](../lab/index.md?lesson=first-model)
to see how changing the growth rate affects recovery.
