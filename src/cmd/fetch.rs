use crate::constants::{
    HUMIDIFI_MARKET_1, HUMIDIFI_MARKET_1_USDC, HUMIDIFI_MARKET_1_WSOL, HUMIDIFI_MARKET_2,
    HUMIDIFI_MARKET_2_USDC, HUMIDIFI_MARKET_2_WSOL, HUMIDIFI_MARKET_3, HUMIDIFI_MARKET_3_USDC,
    HUMIDIFI_MARKET_3_WSOL, HUMIDIFI_MARKETS, SOLFI_MARKETS, USDC, WSOL,
};
use crate::types::{AccountWithAddress, FetchMetadata};
use solana_pubkey::Pubkey;
use solana_rpc_client::nonblocking::rpc_client::RpcClient;
use solana_sdk::commitment_config::CommitmentConfig;
use spl_associated_token_account::get_associated_token_address;

pub async fn fetch_and_persist_accounts(rpc_url: String) -> eyre::Result<()> {
    let client = RpcClient::new_with_commitment(rpc_url, CommitmentConfig::confirmed());
    let addresses: Vec<Pubkey> = vec![
        WSOL,
        USDC,
        HUMIDIFI_MARKET_1,
        HUMIDIFI_MARKET_2,
        HUMIDIFI_MARKET_3,
        HUMIDIFI_MARKET_1_WSOL,
        HUMIDIFI_MARKET_1_USDC,
        HUMIDIFI_MARKET_2_WSOL,
        HUMIDIFI_MARKET_2_USDC,
        HUMIDIFI_MARKET_3_WSOL,
        HUMIDIFI_MARKET_3_USDC,
    ];
    tracing::info!("Total accounts to fetch: {}", addresses.len());
    tracing::info!("Fetching accounts");
    let resp = client
        .get_multiple_accounts_with_commitment(&addresses, CommitmentConfig::processed())
        .await?;
    let results = resp
        .value
        .iter()
        .zip(addresses)
        .filter_map(|(account, address)| {
            Some(AccountWithAddress { address, account: account.clone()? })
        })
        .collect::<Vec<_>>();

    for result in &results {
        result.save_to_file()?;
    }

    let metadata = FetchMetadata::new(resp.context.slot);
    metadata.save_to_file()?;
    tracing::info!("Done");

    Ok(())
}
