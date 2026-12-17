"""Command line interface

See `industry` for the command syntax.

Examples
--------

    industry catalog -y 2022 -S DE -o catalog_DE_2022.csv

writes the 2022 catalog for Delaware to `catalog_DE_2022.csv`. Add `-v` to
report the progress of each stage on standard error.
"""

import sys
import argparse
import logging
import warnings

_logger = logging.getLogger(__file__)

def main(argv:list[str]|None=None) -> int:
    """Command line entry point

    Arguments
    ---------

      - `argv`: command line arguments (default `sys.argv[1:]`)

    Returns
    -------

      - `int`: exit code (0 on success)
    """
    parser = argparse.ArgumentParser(prog="industry",
        description="Catalog of US industrial and agricultural electric loads",
        epilog="See https://www.eudoxys.com/industry for full documentation.")
    parser.add_argument("command",choices=["catalog"])
    parser.add_argument("-y","--year",type=int,help="catalog year (2018 or later)")
    parser.add_argument("-S","--states",help="comma separated state codes (default all)")
    parser.add_argument("--no-utilities",dest="utilities",action="store_false",
        help="skip utility and balancing authority assignment")
    parser.add_argument("--no-aggregate",dest="aggregate",action="store_false",
        help="leave out the aggregate rows of loads at or below 1 MW by county and NAICS code")
    parser.add_argument("-o","--output",help="output CSV file (default standard output)")
    parser.add_argument("--refresh",action="store_true",help="download the source data again")
    parser.add_argument("--version",action="version",
        version=f"%(prog)s {sys.modules[__package__].__version__}")
    parser.add_argument("-d","--debug",action="store_true",
        help="enable debug logging and traceback on exceptions")
    parser.add_argument("-v","--verbose",action="store_true",
        help="report progress on standard error while processing commands")
    parser.add_argument("-w","--warning",action="store_true",
        help="enable warning messages from python")
    args = parser.parse_args(argv)

    if args.debug:
        logging.basicConfig(level=logging.DEBUG,force=True)
    elif args.verbose:
        logging.basicConfig(level=logging.INFO,format="[industry] %(message)s",force=True)
    else:
        logging.basicConfig(level=logging.WARNING,force=True)
    if not args.warning:
        warnings.simplefilter("ignore")

    try:
        if args.year is None:
            raise ValueError("catalog requires -y|--year")
        from industry.catalog import Catalog # pylint: disable=import-outside-toplevel
        states = [x.strip().upper() for x in args.states.split(",")] if args.states else None
        data = Catalog(args.year,states=states,utilities=args.utilities,
            aggregate=args.aggregate,refresh=args.refresh)
        data.to_csv(sys.stdout if args.output is None else args.output,index=False)
        _logger.info(f"wrote {len(data)} rows to {args.output or 'standard output'}")
        return 0
    except Exception as err: # pylint: disable=broad-exception-caught
        if args.debug:
            raise
        print(f"ERROR [industry]: {err}",file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
