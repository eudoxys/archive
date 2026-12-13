"""Estimator clusters of an interconnection

Load estimates (`archive.loads`) need each county's cluster medoid, whose
TSGAM harmonics configure `loads.estimator.Estimator`. The WECC clusters
come from `eudoxys/wecc`; this module computes the clusters of the EAST
and ERCOT interconnections the same way, by k-means clustering of the
counties' 2018 `elec_total_MW` load shapes with `loads.cluster.Cluster`
(`DESIGN.md` decisions 11 and 12), and replaces that interconnection's rows
of `clusters.csv`.

Syntax
------

    archive clusters INTERCONNECTION [-K|--clusters K] [-r|--refresh]

Examples
--------

    archive clusters ERCOT

clusters the 199 ERCOT counties into 6 clusters and writes their rows to
`archive/clusters.csv` (commit that file through a pull request).

From Python:

    from archive.clusters import clusters
    data = clusters("ERCOT",k=6)

`data` is indexed by `county_st` with the columns `interconnection` and
`medoid`.

Caveats
-------

  - Clustering reads every county's 2018 reference load from `loads`, so
    it takes hours on an empty `loads` cache (EAST: 2,502 counties). Run
    `archive loads ST 2018` for the states first, or let `loads` build them.

  - Medoids that are not in `clusters_harmonics.csv` use
    `archive.loads.DEFAULT_HARMONICS` until their harmonics are chosen with
    `loads/_explore/explore_estimator.py` (assumption, decision 12).

  - `K=6` is the WECC choice (assumption); it is not tuned for EAST or
    ERCOT.
"""

import logging

import pandas as pd

from archive import regions

_logger = logging.getLogger(__file__)

K = 6
"""Default number of clusters (the WECC choice; assumption)"""

COLUMN = "elec_total_MW"
"""Load column clustered"""

def clusters(interconnection:str,k:int=K,refresh:bool=False) -> pd.DataFrame:
    """Cluster the counties of an interconnection

    Arguments
    ---------

      - `interconnection`: interconnection name (see `archive.regions`)

      - `k`: number of clusters

      - `refresh`: rebuild the `loads` data of the counties

    Returns
    -------

      - `pandas.DataFrame`: index `county_st` (`County ST`), columns
        `interconnection` and `medoid`
    """
    from loads.cluster import Cluster # pylint: disable=import-outside-toplevel
    name = regions.interconnection_name(interconnection)
    assert isinstance(k,int) and k > 1, f"{k=} must be an integer greater than 1"
    data = regions.index()
    data = data[data.interconnection == name]
    counties = [f"{x} {y}" for x,y in data[["COUNTY","ST"]].values]
    cluster = Cluster(counties,COLUMN,refresh=refresh)
    cluster.kmeans(n_clusters=k)
    rows = [[county,name,medoid] for medoid,members in zip(cluster.medoids,cluster.members)
        for county in members]
    return pd.DataFrame(rows,columns=["county_st","interconnection","medoid"]).set_index("county_st")

def merge(data:pd.DataFrame,path:str) -> pd.DataFrame:
    """Replace the rows of an interconnection in a clusters file

    Arguments
    ---------

      - `data`: result of `clusters()` for one interconnection

      - `path`: clusters file (`county_st,interconnection,medoid`), updated
        in place

    Returns
    -------

      - `pandas.DataFrame`: the new contents of the file
    """
    names = set(data.interconnection)
    old = pd.read_csv(path,index_col="county_st")
    new = pd.concat([old[~old.interconnection.isin(names)],data]).sort_values(["interconnection","county_st"])
    new.index.name = "county_st"
    new.to_csv(path)
    return new
