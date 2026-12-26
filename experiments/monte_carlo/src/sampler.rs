use rand::Rng;
use rand_distr::{Beta, Binomial, Distribution, Gamma, Poisson};

use crate::{Config, Team};

const TEMPO: f64 = 8.0;
const INTENSITY: f64 = 10.0;
const CORNER_POWER: f64 = 0.7;
const CARD_POWER: f64 = 0.8;
const TARGET_CONCENTRATION: f64 = 22.0;
const CONVERSION_CONCENTRATION: f64 = 35.0;

fn poisson(rng: &mut impl Rng, mean: f64) -> u32 {
    if mean == 0.0 {
        return 0;
    }
    Poisson::new(mean).unwrap().sample(rng) as u32
}

fn negative_binomial(rng: &mut impl Rng, mean: f64, mix: &Gamma<f64>, factor: f64) -> u32 {
    if mean <= 0.0 {
        return 0;
    }
    let adjusted_mean = (mean * factor).max(1e-6);
    // A gamma-mixed Poisson has the same negative binomial law used by NumPy.
    let rate = mix.sample(rng) * adjusted_mean;
    poisson(rng, rate)
}

pub struct Prepared {
    mix: [Gamma<f64>; 4],
    target: Beta<f64>,
    conversion: Beta<f64>,
}

impl Prepared {
    pub fn new(team: &Team) -> Self {
        Self {
            mix: team.dispersion.map(|r| Gamma::new(r, r.recip()).unwrap()),
            target: beta(team.target, TARGET_CONCENTRATION),
            conversion: beta(team.conversion, CONVERSION_CONCENTRATION),
        }
    }
}

fn beta(probability: f64, concentration: f64) -> Beta<f64> {
    let p = probability.clamp(0.01, 0.99);
    let alpha = (p * concentration).max(0.2);
    let beta = ((1.0 - p) * concentration).max(0.2);
    Beta::new(alpha, beta).unwrap()
}

fn beta_binomial(rng: &mut impl Rng, trials: u32, distribution: &Beta<f64>) -> u32 {
    if trials == 0 {
        return 0;
    }
    let rate = distribution.sample(rng);
    Binomial::new(u64::from(trials), rate).unwrap().sample(rng) as u32
}

fn team_draw(
    rng: &mut impl Rng,
    team: &Team,
    prepared: &Prepared,
    cfg: &Config,
    tempo: f64,
    intensity: f64,
) -> [u32; 6] {
    let shots_mean = team.shots * cfg.remaining;
    let (shots, target, goals) = if cfg.poisson {
        let target_mean = shots_mean * team.target;
        let goal_mean = target_mean * team.conversion;
        let goals = poisson(rng, goal_mean);
        let target = goals + poisson(rng, (target_mean - goal_mean) * tempo);
        let shots = target + poisson(rng, (shots_mean - target_mean) * tempo);
        (shots, target, goals)
    } else {
        let shots = negative_binomial(rng, shots_mean, &prepared.mix[0], tempo);
        let target = beta_binomial(rng, shots, &prepared.target);
        let goals = beta_binomial(rng, target, &prepared.conversion);
        (shots, target, goals)
    };
    let corners = negative_binomial(
        rng,
        team.corners * cfg.remaining,
        &prepared.mix[1],
        tempo.powf(CORNER_POWER),
    );
    let cards = negative_binomial(
        rng,
        team.cards * cfg.remaining,
        &prepared.mix[2],
        intensity.powf(CARD_POWER),
    );
    let fouls = negative_binomial(rng, team.fouls * cfg.remaining, &prepared.mix[3], intensity);
    [shots, target, goals, corners, cards, fouls]
}

pub fn draw(rng: &mut impl Rng, cfg: &Config, teams: &[Prepared; 2]) -> [u32; 21] {
    let tempo = Gamma::new(TEMPO, TEMPO.recip()).unwrap();
    let intensity = Gamma::new(INTENSITY, INTENSITY.recip()).unwrap();
    let match_tempo = tempo.sample(rng);
    let match_intensity = intensity.sample(rng);
    let home_tempo = match_tempo * tempo.sample(rng);
    let away_tempo = match_tempo * tempo.sample(rng);
    let home_intensity = match_intensity * intensity.sample(rng);
    let away_intensity = match_intensity * intensity.sample(rng);
    let home = team_draw(rng, &cfg.home, &teams[0], cfg, home_tempo, home_intensity);
    let away = team_draw(rng, &cfg.away, &teams[1], cfg, away_tempo, away_intensity);

    let mut result = [0; 21];
    result[..6].copy_from_slice(&home);
    result[7..13].copy_from_slice(&away);
    // Only future saves can be derived from the opposing attack.
    result[6] = away[1] - away[2];
    result[13] = home[1] - home[2];

    for index in 0..7 {
        result[index] += cfg.home.observed[index];
        result[index + 7] += cfg.away.observed[index];
        result[index + 14] = result[index] + result[index + 7];
    }
    result
}
