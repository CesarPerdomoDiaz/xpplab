use crate::{Dynamics, Error};

/// Guard location and restart convention actually used for a source-defined event model.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EventMode {
    RefinedRk4,
    DenseDopri5,
    Xppaut8,
}

impl EventMode {
    pub fn select(
        dynamics: Dynamics,
        method: &str,
        requested: Option<&str>,
    ) -> Result<Option<Self>, Error> {
        if dynamics != Dynamics::Hybrid {
            return if requested.is_some() {
                Err(Error::new("an explicit event mode requires a hybrid model"))
            } else {
                Ok(None)
            };
        }
        let mode = match (requested, method) {
            (Some("xppaut8"), "rk4") => Self::Xppaut8,
            (None | Some("refined"), "rk4") => Self::RefinedRk4,
            (None | Some("refined"), "dopri5") => Self::DenseDopri5,
            (Some("xppaut8"), _) => {
                return Err(Error::new("historical XPPAUT events require forward RK4"))
            }
            _ => {
                return Err(Error::new(
                    "hybrid models require RK4 or DOPRI5 and a supported event mode",
                ))
            }
        };
        Ok(Some(mode))
    }
    pub fn name(self) -> &'static str {
        match self {
            Self::RefinedRk4 => "rk4_refined",
            Self::DenseDopri5 => "dopri5_dense",
            Self::Xppaut8 => "xppaut8_secant",
        }
    }
}
