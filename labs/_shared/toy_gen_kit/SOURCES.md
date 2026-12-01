# Source-claims ledger

Paper claims this package makes. Each quote is verbatim from the HTML of the paper and is 40 words or fewer. A "…" marks inline math or a citation this line does not spell out. Equation numbers are the papers' numbers. Fixture measurements are not in this file. `python -m toy_gen_kit.selftest` prints those.

| Claim as the fixture states it | Source | Verbatim quote | Where |
| --- | --- | --- | --- |
| The forward process has a closed form at any t: q(x_t \| x_0) = N(sqrt(ᾱ_t) x_0, (1−ᾱ_t) I). `q_sample` is that draw. | s-ddpm | "A notable property of the forward process is that it admits sampling x_t at an arbitrary timestep t in closed form" | Section 2, before equation (4). Equation (4) is that Gaussian. |
| Training minimizes the noise MSE, with t uniform on 1..T. | s-ddpm | "we found it beneficial to sample quality (and simpler to implement) to train on the following variant of the variational bound" | Section 3.4, before equation (14), L_simple. The next sentence says t is uniform between 1 and T. |
| Ancestral update: x_{t−1} = 1/sqrt(α_t) (x_t − β_t/sqrt(1−ᾱ_t) ε_θ) + σ_t z, and z = 0 at t = 1. | s-ddpm | "z ~ N(0, I) if t > 1, else z = 0" | Algorithm 2, step 3. The mean is equation (11) in Section 3.2. In the algorithm body, (1−α_t) is β_t. |
| Reverse-process variance is σ_t² = β̃_t from equation (7), one of the two settings the paper reports as similar. | s-ddpm | "Experimentally, both σ_t² = β_t and σ_t² = β̃_t = … had similar results." | Section 3.2. The omitted factor is β̃_t's definition, equation (7): (1−ᾱ_{t−1})/(1−ᾱ_t) β_t. |
| T = 1000 and betas increase linearly from 1e-4 to 0.02. | s-ddpm | "We set the forward process variances to constants increasing linearly from β_1 = 10^{−4} to β_T = 0.02." | Section 4. The same section says "We set T = 1000 for all experiments". |
| The paper's images are photo integers scaled into [−1, 1]. This fixture does not do that. | s-ddpm | "We assume that image data consists of integers in {0, 1, …, 255} scaled linearly to [−1, 1]." | Section 3.3. These shapes are drawn directly in {−1, +1}. |
| Time enters as a Transformer sinusoidal embedding. Group norm is used. Attention, on the pixel model only, sits at 16×16. | s-ddpm | "We use self-attention at the 16 × 16 feature map resolution." | Section 4. The previous sentences name group normalization and "the Transformer sinusoidal position embedding". |
| Diffusion Adam step size is 2×10^{−4}. | s-ddpm | "We set the learning rate to 2 × 10^{−4} without any sweeping" | Appendix B. Applied here only to the two noise predictors. |
| The ELBO is −KL(q(z\|x) \|\| p(z)) + E[log p(x\|z)]. | s-vae | "the second RHS term is called the (variational) lower bound on the marginal likelihood of datapoint i" | Section 2.2, between equations (1) and (2). Equation (3) is that split. |
| z = μ + σ ε with ε ~ N(0, I). | s-vae | "a valid reparameterization is z = μ + σ ε, where ε is an auxiliary noise variable ε ~ N(0, 1)" | Section 2.4. The code uses σ = exp(0.5 log σ²). |
| The diagonal-Gaussian KL is the Appendix B closed form, summed over latent axes. | s-vae | "can be integrated analytically (see appendix B), such that only the expected reconstruction error … requires estimation by sampling." | Section 2.3. The omitted factor is the expected log p(x\|z). Appendix B gives the Gaussian KL. |
| The reconstruction term is a Gaussian log-density. The encoder is a diagonal Gaussian. | s-vae | "we can let the variational approximate posterior be a multivariate Gaussian with a diagonal covariance structure" | Section 3. The same section says p(x\|z) is a multivariate Gaussian for real-valued data. |
| One noise sample per datapoint is the estimator they used when the minibatch is large. | s-vae | "the number of samples L per datapoint can be set to 1 as long as the minibatch size M was large enough, e.g. M = 100" | Section 2.3. This fixture's batch is 32. |
| Their named optimizers are SGD or Adagrad. This fixture uses Adam for the VAE. | s-vae | "Update parameters using gradients g (e.g. SGD or Adagrad …)" | Algorithm 1. The omitted citation is [DHS10]. |
| One network trains both the conditional and unconditional score by replacing the label with a null token. | s-cfg | "for the unconditional model we can simply input a null token ∅ for the class identifier c when predicting the score" | Section 3.2. Algorithm 1 sets c ← ∅ with probability p_uncond. |
| Guided noise is (1+w) ε(x, c) − w ε(x, ∅). w = 0 leaves the conditional score unchanged. | s-cfg | "We then perform sampling using the following linear combination of the conditional and unconditional score estimates" | Section 3.2, immediately before equation (6), which is that combination. |
| p_uncond = 0.1 is one of the two rates they found about equal, and better than 0.5, on their ImageNet models. | s-cfg | "p_uncond ∈ {0.1, 0.2} perform about equally as well as each other." | Section 4.2. The sentence before says p_uncond = 0.5 performs worse than those two. |
| DDIM with σ = 0 drops the random-noise term. α_0 = 1. | s-ddim | "We note another special case when σ_t = 0 for all t" | Section 4.1. Equation (12) is the update, and that paragraph defines α_0 := 1. Their α is Ho's ᾱ. |
| The short trajectory is the linear rule τ_i = floor(c i), which they used off CIFAR10. | s-ddim | "Linear: we select the timesteps such that τ_i = floor(c i) for some c" | Appendix D.2. The next sentences say they used quadratic on CIFAR10 and linear on the other datasets. |
| The latent model is trained by noise prediction in a latent code, then decoded in one pass. | s-ldm | "we apply them in the latent space of powerful pretrained autoencoders." | Abstract. Equation (2) in Section 3.2 is L_LDM = E[\|\|ε − ε_θ(z_t, t)\|\|²] over the encoder output, ε, and t. |

Sources:

- s-ddpm: Ho, Jain, Abbeel, 2020, https://arxiv.org/abs/2006.11239
- s-vae: Kingma and Welling, 2013, https://arxiv.org/abs/1312.6114
- s-ldm: Rombach et al., CVPR 2022, https://openaccess.thecvf.com/content/CVPR2022/html/Rombach_High-Resolution_Image_Synthesis_With_Latent_Diffusion_Models_CVPR_2022_paper.html (quotes taken from the ar5iv HTML of arXiv:2112.10752)
- s-cfg: Ho and Salimans, 2022, https://arxiv.org/abs/2207.12598
- s-ddim: Song, Meng, Ermon, 2020, https://arxiv.org/abs/2010.02502

No claim is made that this fixture reproduces any paper's FID, IS, likelihood, or sample figure.
