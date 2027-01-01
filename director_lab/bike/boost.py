"""LightGBM worker. Predict a station-hour using information through hour h-1 only."""
from pathlib import Path
import sys
import numpy as np
import lightgbm as lgb

def predictors(x):
    X, y, days = [], [], []
    for d in range(28,len(x)):
        for h in range(1,6):
            for g in range(6):
                # Jan 1 2026 is Thursday. Each day contains 05 through 10.
                wd = (d+3)%7
                series = x[d-28:d,h,g]
                typical = series[((np.arange(d-28,d)+3)%7>=5)==(wd>=5)]
                X.append([g,h,wd,int(wd>=5),x[d,h-1,g],x[d,h-1].sum(),
                          x[d,:h,g].sum(),x[d,:h].sum(),series[-1],series[-7],
                          series[-14],series[-21],series[-28],series[-7:].mean(),series.mean(),
                          typical.mean(),np.median(typical),x[d-7:d,h,:].sum()/7,
                          x[d-7:d,h-1,:].sum()/7])
                y.append(x[d,h,g])
                days.append(d)
    return np.asarray(X), np.asarray(y), np.asarray(days)

def scores(x):
    X,y,d = predictors(x)
    # Two fixed checkpoints, no online refitting on May or June labels.
    designs=[('poisson',7,70),('regression_l1',9,85),('regression',15,70)]
    outputs=[]
    for start,end in [(90,120),(120,181)]:
        train, future = d<start,(d>=start)&(d<end)
        block=[]
        for loss, leaves, trees in designs:
            model=lgb.LGBMRegressor(objective=loss, n_estimators=trees, num_leaves=leaves,
                learning_rate=.055,min_child_samples=32,reg_lambda=2.0,n_jobs=1,random_state=27,
                force_col_wise=True,deterministic=True,verbosity=-1)
            model.fit(X[train],y[train],categorical_feature=[0])
            block.append(np.maximum(0,model.booster_.predict(X[future],num_threads=1)))
        outputs.append(np.column_stack(block))
    return np.vstack(outputs)

if __name__=="__main__":
    matrix=np.loadtxt(Path(__file__).with_name("data")/"demand.csv",dtype=int,
                      delimiter=",",skiprows=1,usecols=range(1,7)).reshape(181,6,6)
    if matrix.min()<0:
        raise ValueError("negative rental count")
    payload="\n".join(",".join(f"{s:.5f}" for s in row) for row in scores(matrix))+"\n"
    sys.stdout.buffer.write(payload.encode("ascii"))
