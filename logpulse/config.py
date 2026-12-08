"""All tunable assumptions live here."""
DATASETS = ["BGL", "HDFS", "Hadoop", "OpenStack"]
SUPERVISED = {"BGL", "HDFS"}          # enough labelled data for a learned detector
TRAIN_FRAC, VAL_FRAC = 0.60, 0.10     # rest (30%) is the held-out test set
MAX_TOKENS = 12                       # same templating as the Day 1 notebook
BAD_LEVELS = {"WARN", "WARNING", "ERROR", "SEVERE", "FATAL", "FAILURE", "CRITICAL", "TRACE"}
FATAL_LEVELS = {"FATAL", "FAILURE", "SEVERE", "CRITICAL"}

BGL_HORIZON_H = 6                     # predict: any alert-tagged line in the next 6 hours
BGL_HISTORY_H = 24                    # features look back at most 24 hours
HDFS_PREFIX_CHOICES = (6, 8, 10, 12)  # early classification after the first k events

BGL_MERGE_GAP_H = 2                   # alerting hours this close form one incident
HDFS_LINK_SECONDS = 600               # blocks must start this close to be linked
HDFS_LINK_JACCARD = 0.5               # and share this much of their event mix
