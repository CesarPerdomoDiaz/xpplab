# Identifying stiffness from free vibration

How much does a larger release displacement help distinguish linear from cubic stiffness? This study fits the displacement of an undamped, unit-mass oscillator. All observations are synthetic. For a mass of unknown value, free motion identifies stiffness divided by mass.

The mechanical model is $\ddot{x}=-\alpha x-\beta x^3$. For a release from rest at $x(0)=A$, the exact displacement is

$$
x(t)=A\,\mathrm{cn}(\omega t\mid m),\qquad
\omega^2=\alpha+\beta A^2,\qquad m=\frac{\beta A^2}{2\omega^2}.
$$

Substitution in the differential equation for the Jacobi cosine gives both coefficients. SciPy's `ellipj` takes the parameter $m$, equal to the square of the DLMF modulus. This solution generates observations independently of XPPAUT's integrator. [NIST DLMF, Eq. 22.13.14](https://dlmf.nist.gov/22.13.E14)

## Reproduce the study

With XPP Lab, NumPy, SciPy and Matplotlib installed, run the following from the repository root.

```sh
python examples/studies/nonlinear-spring/study.py --output results/spring
python examples/studies/nonlinear-spring/study.py --output results/spring-noisy --noise-std 0.002 --seed 17
```

Each record contains the original model and script, software versions, engine binary digest, optimizer settings, all three starts and their outcomes, the plotted data, a figure and checksums. For a replay, enter the output directory and run the argument list in `record.json`. Read `traces.csv` to recreate the plot independently. The final release displacement in that table is held out of the fit.

## Experiment and interpretation

1. Release the mass from 0.25 m and 1 m. Measure displacement every 0.1 s from 0 through 4 s. The generating coefficients are $\alpha=2$ s⁻² and $\beta=1.5$ m⁻² s⁻². The optional noise argument adds Gaussian measurement errors to these two records.
2. Minimize the summed squared displacement residuals over both releases using bounded nonlinear least squares, three starting points, and XPPAUT Runge–Kutta predictions. The shared parameter-estimation module integrates the existing forward sensitivity equations to obtain the residual Jacobian. The initial velocities and the unit mass are known. With equal measurement variance, all displacements have equal weight.
3. Use a third release at 0.65 m to check prediction. Compute residuals against the exact solution and repeat each prediction with half the integration step. All times in the table are physical observation times.
4. Inspect the singular values of the displacement Jacobian scaled by the fitted coefficients. Their ratio measures local conditioning for relative parameter perturbations. At small displacement, the cubic force contributes little and a fit can trade off the two stiffness terms.

In the noise-free Windows sensitivity-based run, all three starts recovered both coefficients within $10^{-6}$. The held-out RMS displacement error was $3.86\times10^{-8}$ m or smaller. Halving the integration step changed the predicted displacements by less than $5\times10^{-10}$ m. The low-amplitude Jacobian had a condition number of about 858. Adding the larger release reduced it to 7.4. The estimated local parameter correlation was −0.945. With 0.002 m Gaussian noise and seed 17 the held-out RMS displacement error was 0.0003652 m. These values describe this design, parameter pair, and synthetic observations. They provide no measurement of a physical spring or guarantee of global identifiability.
