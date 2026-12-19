SELECT COUNT(*) FROM source_data s JOIN target_data t ON s.clustered=t.id WHERE s.val IS NOT NULL AND t.rank_value BETWEEN 50666789 AND 51666791;
