# Standard Bookify Benchmark Prompt (v0.2.x)

Paste the prompt below, unchanged, into a **fresh conversation** opened in an **empty directory**. Bookify must already be installed (`bookify toolchain doctor --json` reports `"ok": true`, and `bookify skill install` has been run for the harness). Start a stopwatch when you send it.

Record the harness and model alongside `benchmark-result.json`.

````text
Use the Bookify skill in `teachable` mode to author, build, visually inspect and verify a short A4 study monograph with a practice workbook titled "Gradient Descent and Regularised Regression". Work only in this directory and work fully autonomously; do not ask me questions.

1. Create `source/brief.md` containing exactly these six supplied facts (locators 1–6), and treat it as the only source:
   1. Linear observation model: $y = \mathbf{A}x + \varepsilon$, with $x \in \mathbb{R}^n$, $y \in \mathbb{R}^m$, and zero-mean noise $\varepsilon$.
   2. Ridge (Tikhonov): $J_\lambda(x) = \frac{1}{2}\|\mathbf{A}x - y\|_2^2 + \frac{\lambda}{2}\|x\|_2^2$ with $\lambda > 0$. Its unique minimiser satisfies $(\mathbf{A}^\top\mathbf{A} + \lambda \mathbf{I}) \hat{x}_\lambda = \mathbf{A}^\top y$.
   3. Lasso: $F(x) = \frac{1}{2}\|\mathbf{A}x - y\|_2^2 + \lambda\|x\|_1$. Fermat optimality: $0 \in \mathbf{A}^\top(\mathbf{A}x^* - y) + \lambda \partial\|x^*\|_1$.
   4. ISTA: $x^{(t+1)} = \operatorname{prox}_{\eta \lambda \|\cdot\|_1}(x^{(t)} - \eta \mathbf{A}^\top(\mathbf{A}x^{(t)} - y))$. Soft-thresholding is $v_j - \tau$ if $v_j > \tau$, $0$ if $|v_j| \le \tau$, and $v_j + \tau$ if $v_j < -\tau$.
   5. For convex, $L$-smooth $f$, ISTA achieves an $O(1/t)$ objective gap. Nesterov-accelerated FISTA achieves $O(1/t^2)$ with $\theta_{t+1} = \frac{1 + \sqrt{1 + 4\theta_t^2}}{2}$.
   6. Forming normal equations squares the condition number: $\kappa_2(\mathbf{A}^\top\mathbf{A}) = \kappa_2(\mathbf{A})^2$. Ridge damping bounds it by $(\sigma_{\max}^2 + \lambda)/(\sigma_{\min}^2 + \lambda)$.

2. Author `book.yaml` with cover `cover-3`, 3 chapters + 1 appendix, containing at least:
   - 8 display equations, including a matrix, a summation and a piecewise `cases(...)`;
   - 1 CeTZ process diagram (the ISTA/FISTA iteration loop);
   - 1 synthetic line chart (objective gap vs. iteration, ISTA vs. FISTA);
   - 1 comparison table (ridge vs. lasso);
   - 1 worked example;
   - 4 distinct human error-recovery exercise workspaces, one of them a padded fill-in table;
   - working § cross-references.

3. Run the full offline pipeline:
   - `bookify manuscript check` and `bookify design check` until both pass;
   - `bookify build --offline` to `dist/book.pdf`, then build a second time and prove the two PDFs are byte-identical;
   - `bookify figures contact-sheet`, look at every page, fix any layout or label defects, and rebuild;
   - `bookify verify` until the gate reports `pass` (18/18). Answer any remaining warnings in `review-notes.json`.

4. Write `benchmark-result.json`:
   {"elapsedSeconds": <wall time from my message to gate pass>, "buildAttempts": <number of `bookify build` runs>, "pages": <A4 pages>, "gate": "<pass|fail>", "captionsMaxDeltaPt": <max caption centring delta from verify>, "warnings": [<remaining warning ids>], "pdfSha256": "<sha256 of dist/book.pdf>"}

5. Finish with a three-line summary: gate result, build attempts, pages.
````

## Recording a run

Add a row to the table in [`benchmarks.md`](benchmarks.md) with the harness, model, wall time (your stopwatch, which wins over `elapsedSeconds` if they differ), builds, pages, gate, max caption Δ, warnings, and the PDF SHA-256 prefix. Run each harness/model **at least 3 times** and report the median plus the range.
