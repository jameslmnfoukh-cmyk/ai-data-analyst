import pytest
from src.validator import validate_sql, SQLValidationError

OK = [
    "SELECT COUNT(*) FROM data",
    "SELECT a, COUNT(*) AS n FROM data GROUP BY a ORDER BY n DESC LIMIT 5",
    "WITH t AS (SELECT * FROM data) SELECT COUNT(*) FROM t",
    "SELECT * FROM data WHERE operateur = 'Set Charge'",   # 'set' dans une valeur : autorisé
]
BAD = [
    "", "DROP TABLE data", "DELETE FROM data", "UPDATE data SET a = 1",
    "SELECT * FROM data; DROP TABLE data",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM autre_table",
    "ATTACH 'x.db'", "COPY data TO 'x.csv'", "PRAGMA database_list",
    "SELECT * FROM data WHERE x = 'abc",                    # guillemet non fermé
]


@pytest.mark.parametrize("sql", OK)
def test_accepte(sql):
    assert validate_sql(sql, {"data"})


@pytest.mark.parametrize("sql", BAD)
def test_refuse(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql, {"data"})