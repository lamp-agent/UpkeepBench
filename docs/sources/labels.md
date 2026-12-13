# Craft label previews with Click

Sources reviewed on 2026-12-13. This workflow compares Click 8.1.8 with 8.2.1.

## Dependency behavior

In [Click 8.1.8's Choice implementation](https://github.com/pallets/click/blob/8.1.8/src/click/types.py#L225-L268)
the constructor retains the supplied sequence. When the wizard replaces a
list's contents in place, the next conversion sees those changes. The
wizard relies on this implementation detail. The old API did not promise
that a mutable list would stay connected to the parameter.

The [8.2 release notes](https://click.palletsprojects.com/en/stable/changes/#version-8-2-0)
describe expanded support for iterables. In the
[8.2.1 implementation](https://github.com/pallets/click/blob/8.2.1/src/click/types.py#L236-L326)
the constructor materializes the choices as a tuple. A later edit to the
original list leaves that tuple unchanged. A wizard can therefore reject
newly loaded finishes and continue accepting withdrawn ones. Both cases
produce ordinary JSON because the wizard treats a rejected choice as a
request to skip an unavailable finish.

The [parameter type guide](https://click.palletsprojects.com/en/stable/parameter-types/#choice)
explains that case-insensitive matching returns an original choice. The
printed spelling in a preview comes from the rack currently in use.

## Simulation boundaries

All makers, racks, finishes and tickets are synthetic. A JSON request
represents the steps of one offline session. The job uses `Choice.convert`
directly, without an interactive terminal. It generates a preview only.
There is no printer, device driver or stock consumption. Only load events
change which finishes are available.

The maker's default finish and rack assignment are separate settings.
Both profiles receive the same sequence of events. The expected previews
are written from the intended ticket decisions. They include a retry after
a rejection, a duplicate after acceptance, a temporarily empty rack and a
reload with changed capitalization. A second maker uses a rack whose
contents stay constant across loads. These ordering and retry rules belong
to the example application.
