SELECT MIN(s.val), MIN(t.rank_value) FROM source_data s JOIN target_data t ON s.shuffled=t.id WHERE s.val IS NOT NULL AND t.rank_value < 76000000;
