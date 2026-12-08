//! Smooth intrinsic identity is retained in bytecode for derivative evaluation.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub(crate) enum Smooth {
    Neg,
    Sin,
    Cos,
    Tan,
    Asin,
    Acos,
    Atan,
    Sinh,
    Cosh,
    Tanh,
    Exp,
    InverseLogistic,
    Ln,
    Log10,
    Sqrt,
}
impl Smooth {
    pub fn value(self, x: f64) -> f64 {
        match self {
            Self::Neg => -x,
            Self::Sin => x.sin(),
            Self::Cos => x.cos(),
            Self::Tan => x.tan(),
            Self::Asin => x.asin(),
            Self::Acos => x.acos(),
            Self::Atan => x.atan(),
            Self::Sinh => x.sinh(),
            Self::Cosh => x.cosh(),
            Self::Tanh => x.tanh(),
            Self::Exp => x.exp(),
            Self::InverseLogistic => {
                let exp = x.exp();
                if exp.is_finite() {
                    1. / (1. + exp)
                } else {
                    // Above exp's overflow threshold, the denominator of
                    // exp(-x)/(1+exp(-x)) rounds to one in binary64.
                    (-x).exp()
                }
            }
            Self::Ln => x.ln(),
            Self::Log10 => x.log10(),
            Self::Sqrt => x.sqrt(),
        }
    }
    pub fn derivative(self, x: f64, value: f64) -> f64 {
        match self {
            Self::Neg => -1.,
            Self::Sin => x.cos(),
            Self::Cos => -x.sin(),
            Self::Tan => 1. / x.cos().powi(2),
            Self::Asin => 1. / (1. - x * x).sqrt(),
            Self::Acos => -1. / (1. - x * x).sqrt(),
            Self::Atan => 1. / (1. + x * x),
            Self::Sinh => x.cosh(),
            Self::Cosh => x.sinh(),
            Self::Tanh => 1. - value * value,
            Self::Exp => value,
            Self::InverseLogistic => {
                let tail = (-x.abs()).exp();
                -tail / (1. + tail).powi(2)
            }
            Self::Ln => 1. / x,
            Self::Log10 => 1. / (x * std::f64::consts::LN_10),
            Self::Sqrt => 0.5 / value,
        }
    }
}
