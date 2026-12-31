# Discover

A spring can overshoot its resting point. A tiny nudge can decide
which valley a bead reaches. **Can you predict the motion?**

## Try a spring or a bead { #experiment }

<link rel="stylesheet" href="../files/discover.css">

<section class="xl-discovery" hidden lang="en" aria-label="Motion and position">
  <div class="discovery-row" role="group" aria-label="Choose a system">
    <button type="button" data-system="damping">Spring</button>
    <button type="button" data-system="pitchfork">Bead</button>
  </div>
  <p data-prompt="damping">Advance time to release the mass from rest. Try damping of 0, then 1. Does the mass cross the dashed line?</p>
  <p data-prompt="pitchfork">Keep the shape at 1. Start just to the left of zero, then just to the right. Can you reach the same valley?</p>
  <div class="discovery-plots">
    <figure>
      <figcaption id="motion-title">Motion</figcaption>
      <svg viewBox="0 0 300 170" role="img" aria-labelledby="motion-title" aria-describedby="motion-values"></svg>
    </figure>
    <figure>
      <figcaption id="graph-title">Position over time</figcaption>
      <svg viewBox="0 0 300 170" role="img" aria-labelledby="graph-title" aria-describedby="motion-values"></svg>
    </figure>
  </div>
  <div class="discovery-row">
    <button type="button" data-play>Play</button>
    <button type="button" data-reset>Reset</button>
    <button type="button" data-share>Share link</button>
  </div>
  <input type="text" aria-label="Copy this link" readonly hidden>
  <div class="discovery-sliders">
    <label>Time <span aria-hidden="true"></span><input type="range" name="time"></label>
    <label>Damping <span aria-hidden="true"></span><input type="range" name="zeta"></label>
    <label>Shape <span aria-hidden="true"></span><input type="range" name="a"></label>
    <label>Starting position <span aria-hidden="true"></span><input type="range" name="start"></label>
  </div>
  <p id="motion-values" role="status" aria-atomic="true"></p>
</section>
<script type="module" src="../files/discover.mjs"></script>

<div class="discovery-links" markdown>

[Run in XPP Lab](../lab/index.md?lesson=damping){ #motion-run .md-button .md-button--primary }
[Spring lesson](damping.md#experiment){ #motion-damping .md-button }
[Bead lesson](pitchfork.md#experiment){ #motion-pitchfork .md-button }
[Compare damping in Research](research.md){ #motion-research }

</div>

<p data-motion-instructions hidden>Watch the dot follow the same position in both views.
For a still comparison, use the arrow keys on the time slider.
Pausing selects the nearest quarter unit. Change a parameter to compare
positions at the same time. Choose <strong>Share link</strong> and copy
the selected address to reopen that instant.</p>

??? tip "What should I see?"
    With **no damping** the spring swings back and forth. With damping
    set to **1** it returns towards the center without crossing it.
    With the **bead**, a shape of **1** gives two valleys. Starting
    exactly at the peak leaves the bead there. Even a small shift
    changes the outcome. Set the shape to **−1** to merge the valleys.
    What becomes of the peak?

??? note "Explore the mathematics"
    Position $x$ increases to the right. Time and position are
    dimensionless. Both views use exact solutions. XPP Lab integrates
    the same equations numerically from time 0 to 12.

    **Spring.** The damping ratio $\zeta$ controls how quickly the
    system loses energy. The mass starts at $x=1$ with zero velocity.
    Its equation is $\ddot x+2\zeta\dot x+x=0$. At $\zeta=0$ the
    position is $\cos t$. At $\zeta=1$ it is $(1+t)e^{-t}$.

    **Bead.** The curve represents potential energy
    $V(x)=x^4/4-ax^2/2$, with a vertical scale that adapts to the
    shape $a$. The bead follows $\dot x=-V'(x)=ax-x^3$. This is an
    idealization with negligible inertia and no noise. The marker
    moves downhill and cannot coast past a minimum.

## Pick another question { #questions }

<div class="discovery-gallery" markdown>

[![](files/fold.svg) **What if we catch a few more fish?** Compare two fishing quotas.](explore.md)
[![](../gallery/img/classic-lorenz.png#only-light)![](../gallery/img/classic-lorenz-dark.png#only-dark) **How long can we predict a chaotic system?** Change one starting digit in the Lorenz model.](lorenz.md)
[![](../gallery/img/classic-logistic_map.png#only-light)![](../gallery/img/classic-logistic_map-dark.png#only-dark) **Why alternate between two values?** Trace a population from generation to generation.](cobweb.md)
[![](../gallery/img/classic-fitzhugh_nagumo.png#only-light)![](../gallery/img/classic-fitzhugh_nagumo-dark.png#only-dark) **What makes a neuron fire?** Adjust the input current and look for spikes.](neuroscience.md)
[![](../gallery/img/classic-lotka_volterra.png#only-light)![](../gallery/img/classic-lotka_volterra-dark.png#only-dark) **Who peaks first?** Follow predators and prey around a cycle.](ecology.md)
[![](../gallery/img/classic-brusselator.png#only-light)![](../gallery/img/classic-brusselator-dark.png#only-dark) **Can a chemical reaction keep time?** Look for a repeating rhythm in the Brusselator.](chemistry.md)

</div>

## Watch and try { #watch }

Watch the [balancing pencil on Strange Lab](https://www.youtube.com/watch?v=PW4pZIWf0oU)
with English audio. Compare its unstable balance with the bead at
the peak. Then [test a prediction in the video course](video-course.md#part-2)
or [choose a guided lesson](course.md).
