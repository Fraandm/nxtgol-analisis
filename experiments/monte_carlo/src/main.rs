//! Standalone lab. One JSON request on stdin, little-endian u32 rows on stdout.
use rand::SeedableRng;
use rand_chacha::ChaCha8Rng;
use rayon::prelude::*;
use serde::Deserialize;
use std::io::{self, Read, Write};
use std::time::Instant;

mod sampler;

#[derive(Clone, Copy, Deserialize)]
#[serde(deny_unknown_fields)]
struct Team {
    shots: f64,
    target: f64,
    conversion: f64,
    corners: f64,
    cards: f64,
    fouls: f64,
    dispersion: [f64; 4],
    observed: [u32; 7],
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Config {
    home: Team,
    away: Team,
    remaining: f64,
    poisson: bool,
    seed: u64,
    count: usize,
    workers: usize,
}

impl Config {
    fn valid(&self) -> bool {
        (1..=500_000).contains(&self.count)
            && (1..=3).contains(&self.workers)
            && (0.0..=1.0).contains(&self.remaining)
            && [self.home, self.away].iter().all(|t| {
                [t.shots, t.corners, t.cards, t.fouls]
                    .iter()
                    .all(|x| (0.0..=200.0).contains(x))
                    && [t.target, t.conversion]
                        .iter()
                        .all(|x| (0.0..=1.0).contains(x))
                    && t.dispersion.iter().all(|x| (0.1..=10000.0).contains(x))
                    && t.observed.iter().all(|&x| x <= 10000)
                    && t.observed[0] >= t.observed[1]
                    && t.observed[1] >= t.observed[2]
            })
    }
}

fn simulate(cfg: &Config) -> Result<Vec<[u32; 21]>, Box<dyn std::error::Error>> {
    if !cfg.valid() {
        return Err("Parámetros fuera del dominio del laboratorio".into());
    }
    let teams = [
        sampler::Prepared::new(&cfg.home),
        sampler::Prepared::new(&cfg.away),
    ];
    let pool = rayon::ThreadPoolBuilder::new()
        .num_threads(cfg.workers)
        .build()?;
    let mut rows = vec![[0; 21]; cfg.count];
    // Stable stream IDs keep results independent of scheduling and worker count.
    pool.install(|| {
        rows.par_chunks_mut(2048)
            .enumerate()
            .for_each(|(id, chunk)| {
                let mut rng = ChaCha8Rng::seed_from_u64(cfg.seed);
                rng.set_stream(id as u64);
                for row in chunk {
                    *row = sampler::draw(&mut rng, cfg, &teams);
                }
            })
    });
    Ok(rows)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut request = Vec::new();
    io::stdin().take(16385).read_to_end(&mut request)?;
    if request.len() > 16384 {
        return Err("Entrada demasiado grande".into());
    }
    let cfg: Config = serde_json::from_slice(&request)?;
    let start = Instant::now();
    let rows = simulate(&cfg)?;
    eprintln!("{}", start.elapsed().as_nanos());
    let mut output = io::BufWriter::new(io::stdout().lock());
    for row in rows {
        for v in row {
            output.write_all(&v.to_le_bytes())?;
        }
    }
    output.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Config {
        let team = Team {
            shots: 13.,
            target: 0.4,
            conversion: 0.3,
            corners: 5.,
            cards: 2.,
            fouls: 10.,
            dispersion: [8., 6., 5., 12.],
            observed: [0; 7],
        };
        Config {
            home: team,
            away: team,
            seed: 42,
            count: 4097,
            remaining: 1.,
            workers: 1,
            poisson: false,
        }
    }

    #[test]
    fn stable_prefix_and_independent_streams() {
        for poisson in [false, true] {
            let mut cfg = fixture();
            cfg.poisson = poisson;
            let rows = simulate(&cfg).unwrap();
            assert_ne!(rows[..2048], rows[2048..4096]);
            cfg.workers = 3;
            cfg.count = 5291;
            let longer = simulate(&cfg).unwrap();
            assert_eq!(rows, longer[..rows.len()]);
            cfg.seed += 1;
            assert_ne!(longer, simulate(&cfg).unwrap());
        }
    }

    #[test]
    fn final_whistle_preserves_asymmetric_observations() {
        let mut cfg = fixture();
        cfg.remaining = 0.;
        cfg.home.observed = [9, 5, 1, 3, 2, 8, 2];
        cfg.away.observed = [8, 4, 2, 4, 3, 9, 4];
        for row in simulate(&cfg).unwrap() {
            assert_eq!(row[..7], cfg.home.observed);
            assert_eq!(row[7..14], cfg.away.observed);
            assert_eq!(row[14..], [17, 9, 3, 7, 5, 17, 6]);
        }
    }

    #[test]
    fn invalid_parameters_fail_before_sampling() {
        let mut cfg = fixture();
        cfg.count = 500001;
        assert!(!cfg.valid());
        cfg.count = 1;
        cfg.home.dispersion[2] = 0.;
        assert!(!cfg.valid());
        cfg.home = cfg.away;
        cfg.away.conversion = f64::NAN;
        assert!(!cfg.valid());
    }
}
