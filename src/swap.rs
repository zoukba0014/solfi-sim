use crate::constants::SOLFI_PROGRAM;
use borsh::{BorshDeserialize, BorshSerialize};
use clap::ValueEnum;
use serde::Serialize;
use solana_pubkey::Pubkey;
use solana_sdk::instruction::{AccountMeta, Instruction};
use solana_sdk::{pubkey, sysvar};
use spl_associated_token_account::get_associated_token_address;
use std::fmt;

const DISCRIMINATOR: u8 = 7;
const CLOCK_PROGRAM: Pubkey = pubkey!("SysvarC1ock11111111111111111111111111111111");

#[derive(Clone, Copy, Default, Debug, PartialEq, Serialize, ValueEnum)]
pub enum SwapDirection {
    #[default]
    SolToUsdc,
    UsdcToSol,
}

impl fmt::Display for SwapDirection {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SwapDirection::SolToUsdc => write!(f, "sol-to-usdc"),
            SwapDirection::UsdcToSol => write!(f, "usdc-to-sol"),
        }
    }
}

fn create_instruction_data(direction: SwapDirection, amount_in: u64) -> Vec<u8> {
    let mut buffer = Vec::with_capacity(9);
    buffer.push(DISCRIMINATOR);
    buffer.extend_from_slice(&amount_in.to_le_bytes());
    buffer.resize(18, 0);
    buffer[17] = direction as u8;
    buffer
}
fn create_humidifi_instruction_data(direction: SwapDirection, amount_in: u64) -> Vec<u8> {
    // let humidifi_param_data = Pubkey::new_unique().as_array().clone(); // Placeholder for swap_id
    // let swap_id = u64::from_le_bytes(humidifi_param_data[0..8].try_into().unwrap());
    // if &humidifi_param_data[8..32] == &[0u8; 24] {
    //     tracing::warn!(
    //         "Using a placeholder swap_id for Humidifi swap instruction data. Please replace with a valid swap_id."
    //     );
    // };
    let temp_pubkey = pubkey!("5qLVvVCNYoNaPbYnfdmAB28rMBwaLAvsDL9pHLFDYFc3");
    let temp_bytes = temp_pubkey.as_array().clone();
    let temp_swap_id = u64::from_le_bytes(temp_bytes[0..8].try_into().unwrap());
    // let unused = &temp_bytes[8..32];
    // tracing::info!("temp swap_id: {}, unused: {:?}", temp_swap_id, unused);
    // let swap_id = get_swap_id();
    // let swap_id = temp_swap_id;
    let swap_id = temp_swap_id;
    let is_base_to_quote = match direction {
        SwapDirection::SolToUsdc => 0_u8,
        SwapDirection::UsdcToSol => 1_u8,
    };

    let mut buffer = Vec::with_capacity(ARGS_LEN);
    let swap_params: SwapParams =
        SwapParams { swap_id, amount_in, is_base_to_quote, padding: [0; 7] };
    buffer.extend_from_slice(&swap_params.try_to_vec().unwrap());
    buffer.extend_from_slice(&[HUMIDIFI_SWAP_SELECTOR]);
    // tracing::info!("buffer before obfuscation: {:?}", &buffer);
    obfuscate_instruction_data(&mut buffer);
    // tracing::info!("buffer: {}", hex::encode(&buffer));
    // let buffer = hex::decode("3aff2fffe2baebc31998f917e7baeac338ff2dffe0bae9c33d").unwrap();
    return buffer;
}
fn get_swap_id() -> u64 {
    loop {
        let humidifi_param_data = Pubkey::new_unique().as_array().clone(); // Placeholder for swap_id
        let swap_id = u64::from_le_bytes(humidifi_param_data[0..8].try_into().unwrap());
        if &humidifi_param_data[8..32] == &[0u8; 24] {
            // tracing::warn!(
            //     "Using a placeholder swap_id for Humidifi swap instruction data. Please replace with a valid swap_id."
            // );
        } else {
            println!("Using swap_id: {}", swap_id);
            return swap_id;
        }
    }
}
pub fn create_humidifi_swap_ix(
    direction: SwapDirection,
    market: &Pubkey,
    market_wsol: &Pubkey,
    market_usdc: &Pubkey,
    user: &Pubkey,
    token_a: &Pubkey,
    token_b: &Pubkey,
    amount: u64,
) -> Instruction {
    Instruction {
        program_id: crate::constants::HUMIDIFI_PROGRAM,
        accounts: vec![
            AccountMeta::new(*user, true),
            AccountMeta::new(*market, false),
            AccountMeta::new(*market_wsol, false),
            AccountMeta::new(*market_usdc, false),
            AccountMeta::new(get_associated_token_address(user, token_a), false),
            AccountMeta::new(get_associated_token_address(user, token_b), false),
            AccountMeta::new_readonly(CLOCK_PROGRAM, false),
            AccountMeta::new_readonly(spl_token::id(), false),
            AccountMeta::new_readonly(sysvar::instructions::id(), false),
        ],
        data: create_humidifi_instruction_data(direction, amount),
    }
}

pub fn create_swap_ix(
    direction: SwapDirection,
    market: &Pubkey,
    user: &Pubkey,
    token_a: &Pubkey,
    token_b: &Pubkey,
    amount: u64,
) -> Instruction {
    Instruction {
        program_id: SOLFI_PROGRAM,
        accounts: vec![
            AccountMeta::new(*user, true),
            AccountMeta::new(*market, false),
            AccountMeta::new(get_associated_token_address(market, token_a), false),
            AccountMeta::new(get_associated_token_address(market, token_b), false),
            AccountMeta::new(get_associated_token_address(user, token_a), false),
            AccountMeta::new(get_associated_token_address(user, token_b), false),
            AccountMeta::new_readonly(spl_token::id(), false),
            AccountMeta::new_readonly(sysvar::instructions::id(), false),
        ],
        data: create_instruction_data(direction, amount),
    }
}

const ARGS_LEN: usize = 25;
#[derive(BorshDeserialize, BorshSerialize)]
pub struct SwapParams {
    pub swap_id: u64,
    pub amount_in: u64,
    pub is_base_to_quote: u8,
    pub padding: [u8; 7],
}
impl SwapParams {}

pub fn obfuscate_instruction_data(data: &mut [u8]) {
    let mut qwords = data.chunks_exact_mut(8);
    let mut pos_mask = 0_u64;
    while let Some(qword) = qwords.next().map(|q| unsafe { &mut *q.as_mut_ptr().cast::<u64>() }) {
        *qword ^= HUMIDIFI_IX_DATA_KEY;
        *qword ^= pos_mask;
        pos_mask = pos_mask.wrapping_add(0x0001_0001_0001_0001);
    }
    let remainder = qwords.into_remainder();
    let mut rem = 0_u64;
    unsafe {
        core::ptr::copy_nonoverlapping(
            remainder.as_ptr(),
            &mut rem as *mut u64 as *mut u8,
            remainder.len(),
        );
    }
    rem ^= HUMIDIFI_IX_DATA_KEY;
    rem ^= pos_mask;
    unsafe {
        core::ptr::copy_nonoverlapping(
            &rem as *const u64 as *const u8,
            remainder.as_mut_ptr(),
            remainder.len(),
        )
    }
}
pub const HUMIDIFI_SWAP_SELECTOR: u8 = 0x4;
const HUMIDIFI_IX_DATA_KEY_SEED: [u8; 32] = [
    58, 255, 47, 255, 226, 186, 235, 195, 123, 131, 245, 8, 11, 233, 132, 219, 225, 40, 79, 119,
    169, 121, 169, 58, 197, 1, 122, 9, 216, 164, 149, 97,
];
pub const HUMIDIFI_IX_DATA_KEY: u64 = u64::from_le_bytes([
    HUMIDIFI_IX_DATA_KEY_SEED[0],
    HUMIDIFI_IX_DATA_KEY_SEED[1],
    HUMIDIFI_IX_DATA_KEY_SEED[2],
    HUMIDIFI_IX_DATA_KEY_SEED[3],
    HUMIDIFI_IX_DATA_KEY_SEED[4],
    HUMIDIFI_IX_DATA_KEY_SEED[5],
    HUMIDIFI_IX_DATA_KEY_SEED[6],
    HUMIDIFI_IX_DATA_KEY_SEED[7],
]);
