
# Seed Corpus Validation Report

## Summary
- **Total Examples**: 7
- **Passed**: 1 (14.3%)
- **Failed**: 6 (85.7%)

## Failed Queries

### Example 1
- **Question**: Show me the current era
- **Error**: Value "START_BLOCK_DESC" does not exist in "ErasOrderBy" enum. Did you mean the enum value "START_TIME_DESC", "CREATED_BLOCK_DESC", or "START_TIME_ASC"?
query {
  eras(first: 1, orderBy: START_BLOCK_DESC) {
    nodes {
      id
      startBlock
      endBlock
      totalRewards
    }
  }
}

### Example 2
- **Question**: List all delegators for indexer xyz789
- **Error**: Field "indexerId" is not defined by type "DelegatorFilter".
query {
  delegators(filter: { indexerId: { equalTo: "xyz789" } }) {
    nodes {
      id
      amount
      delegator {
        id
      }
      createdAt
    }
    totalCount
  }
}

### Example 3
- **Question**: What indexers are active in era 100?
- **Error**: Cannot query field "indexerEras" on type "Query". Did you mean "indexers", "indexer", "indexerReward", "indexerRewards", or "indexerStake"?
query {
  indexerEras(filter: { eraId: { equalTo: "100" } }) {
    nodes {
      indexer {
        id
        metadata
        totalStake
      }
      rewards
      queryCount
    }
  }
}

### Example 4
- **Question**: Show me the top 10 indexers by total stake with their delegator count
- **Error**: Cannot query field "delegators" on type "Indexer". Did you mean "delegations"?
query {
  indexers(first: 10, orderBy: TOTAL_STAKE_DESC, filter: { active: { equalTo: true } }) {
    nodes {
      id
      metadata
      totalStake
      commission
      delegators {
        totalCount
      }
    }
  }
}

### Example 5
- **Question**: Get the total rewards distributed in the last 5 eras
- **Error**: Value "START_BLOCK_DESC" does not exist in "ErasOrderBy" enum. Did you mean the enum value "START_TIME_DESC", "CREATED_BLOCK_DESC", or "START_TIME_ASC"?
query {
  eras(first: 5, orderBy: START_BLOCK_DESC) {
    nodes {
      id
      totalRewards
      indexerRewards
      delegatorRewards
    }
    aggregates {
      sum {
        totalRewards
      }
    }
  }
}

### Example 6
- **Question**: What is the average commission rate across all active indexers?
- **Error**: Cannot query field "commission" on type "IndexerAverageAggregates". Did you mean "commissionEra"?
query {
  indexers(filter: { active: { equalTo: true } }) {
    aggregates {
      average {
        commission
      }
    }
    totalCount
  }
}
