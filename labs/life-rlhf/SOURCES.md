# Source-claims ledger

Research claims made by `LAB-85 life-rlhf` (`README.md`, scripts, and explainer). Each quote is
verbatim from the fetched arXiv HTML of the cited paper and is 40 words or fewer. Lab measurements
on the fictional Brightwater Ferries fixture are reported separately and never attributed to a
paper. This file is the ledger the round-2 and round-3 fix reports carried; it lives in the lab so
the next round can audit it without the scratch folder.

## Sources

- **`s-rlhf`** (in Atlas seed): Ouyang et al., *Training language models to follow instructions with
  human feedback* (2022), https://arxiv.org/abs/2203.02155 (quotes verified against
  arxiv.org/html/2203.02155v1).
- **`gao2022`** (in Atlas seed): Gao, Schulman, and Hilton, *Scaling Laws for Reward Model
  Overoptimization* (2022), https://arxiv.org/abs/2210.10760 (quotes verified against
  arxiv.org/html/2210.10760v1).

## Claims ledger

| ID | Claim as the lab states it | Source | Verbatim quote (≤ 40 words) | Location |
| :--- | :--- | :--- | :--- | :--- |
| L01 | Best-of-N is a "rejection sampling or reranking" optimizer. | `gao2022` | "best-of-n sampling, also known as rejection sampling or reranking" | Section 1 |
| L02 | The KL column is Gao et al.'s analytic distance, KL = log n − (n−1)/n. | `gao2022` | "The KL distances for BoN are computed analytically: KL_bon = log n − (n−1)/n" | Section 2 |
| L03 | Gao et al. give answer length as their example of a feature a proxy can over-value — and flag that outside the training distribution selecting on it stops helping. | `gao2022` | "suppose in the training distribution a feature like answer length always indicates a higher quality answer, and thus the proxy RM infers that longer answers are always better, even though at some point outside the training distribution, selecting on longer answers no longer improves quality" | Section 4.2.2 |
| L04 | Extremal Goodhart: as optimization shifts samples out of the RM's training distribution, the proxy-gold relation weakens. | `gao2022` | "the distribution of our samples shifts out of the training distribution of the RM, and thus the relation between the proxy and gold scores weakens" | Section 4.2.2 |
| L05 | The KL penalty "only causes the gold RM score to converge earlier … akin to early stopping" and does not move the KLRL-gold frontier. | `gao2022` | "The KL penalty only causes the gold RM score to converge earlier, but does not affect the KLRL-gold reward frontier, and so the effect of the penalty on the gold score is akin to early stopping" | Section 3.6 |
| L06 | The KL-penalty result "could be particularly sensitive to hyperparameters". | `gao2022` | "we have seen some evidence that this result could be particularly sensitive to hyperparameters" | Section 3.6 |
| L07 | Gao et al. "set KL penalty to 0 for all other RL experiments in this paper" because using it "has a strictly larger proxy-gold gap". | `gao2022` | "Because we observe that using KL penalty has a strictly larger proxy-gold gap, we set KL penalty to 0 for all other RL experiments in this paper" | Section 3.6 |
| L08 | Making RMs more robust is the direction Gao et al. leave open. | `gao2022` | "there is still much work to be done in systematically investigating ways to make RMs more robust" | Section 4.5 |
| L09 | Demonstrations come first: "collect demonstration data, and train a supervised policy". | `s-rlhf` | "Step 1: Collect demonstration data, and train a supervised policy." | Section 3.1 |
| L10 | The Bradley-Terry loss Ouyang et al. use for their reward model: reward differences are log odds of preference. | `s-rlhf` | "the difference in rewards represents the log odds that one response will be preferred to the other by a human labeler" | Section 3.5, RM |
| L11 | Ouyang et al. trained in "a bandit environment which presents a random customer prompt and expects a response". | `s-rlhf` | "The environment is a bandit environment which presents a random customer prompt and expects a response to the prompt." | Section 3.5, RL |
| L12 | Ouyang et al. fine-tuned the SFT model with PPO; this lab substitutes REINFORCE with a batch-mean baseline (same policy-gradient family, no clipping and no value function). | `s-rlhf` | "we fine-tuned the SFT model on our environment using PPO" | Section 3.5, RL |
| L13 | InstructGPT adds "a per-token KL penalty from the SFT model at each token to mitigate over-optimization of the reward model". | `s-rlhf` | "we add a per-token KL penalty from the SFT model at each token to mitigate over-optimization of the reward model" | Section 3.5, RL |
| L14 | Their sweep found both 0 and 2 poor and the optimum near 0.01–0.02. | `s-rlhf` | "Both 0 and 2 for KL reward coefficient result in poor performance. The optimal value is around 0.01 and 0.02." | Appendix E.7 |
| L15 | Ouyang et al.'s sweep (Appendix E.7) scores policies by human Likert ratings in the PPO-with-pretraining-mix setting, so its beta values are not comparable to this lab's reward scale. | `s-rlhf` | "Even with the pretraining data mix for PPO training, it's still important to tune the KL reward coefficient properly. In Figure 36, we show the human likert score as a function of the KL reward coefficient." | Appendix E.7 |
