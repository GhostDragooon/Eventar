"""Schemathesis hooks for C3d: a PDF serializer (the schema declares application/pdf) and real ids for path parameters 70% of the time, so operations reach their core logic and still see malformed ids."""
import json, os, random
import schemathesis

IDS = json.load(open(os.environ["SC_IDS"]))


@schemathesis.serializer("application/pdf")
def pdf(ctx, value):
    return {"data": value if isinstance(value, bytes) else str(value).encode()}


@schemathesis.hook
def map_path_parameters(context, path_parameters):
    for k in path_parameters or {}:
        if k in IDS and random.random() < 0.7:
            path_parameters[k] = IDS[k]
    return path_parameters
