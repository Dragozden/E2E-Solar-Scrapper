with fixtures(voc, beta, cell_c, expected) as (values
    (50, -0.3, 25, 50), (50, -0.3, -15, 56), (50, -0.3, 0, 53.75),
    (50, null, -15, null), (50, 0.3, -15, null), (50, -0.3, 30, null),
    (null, -0.3, -15, null), (50, -0.3, null, null)
)
select * from fixtures
where ({{ pv_cold_module_voc('voc', 'beta', 'cell_c') }}) is distinct from expected
