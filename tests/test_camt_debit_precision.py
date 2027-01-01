"""CAMT debit signs must not round amounts to the caller's precision."""

from decimal import Decimal, localcontext

import pytest

from bankstatementparser.camt_parser import CamtParser


@pytest.mark.parametrize("details", ["", "<NtryDtls><TxDtls/></NtryDtls>"])
def test_debit_precision(details: str) -> None:
    """The same debit keeps its cents in balance, eager and streaming output."""
    parser = CamtParser.from_string(f"""
    <Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">
      <BkToCstmrStmt><Stmt><Id>SYNTH</Id>
        <Acct><Id><Othr><Id>TEST</Id></Othr></Id><Ccy>EUR</Ccy></Acct>
        <Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp>
          <Amt Ccy="EUR">12345.67</Amt><CdtDbtInd>DBIT</CdtDbtInd>
          <Dt><Dt>2026-01-01</Dt></Dt>
        </Bal>
        <Ntry><Amt Ccy="EUR">12345.67</Amt><CdtDbtInd>DBIT</CdtDbtInd>
          {details}
        </Ntry>
      </Stmt></BkToCstmrStmt>
    </Document>""")
    with localcontext() as ctx:
        ctx.prec = 6
        balance = parser.get_account_balances().iloc[0]["Amount"]
        amount = parser.get_transactions().iloc[0]["Amount"]
        (row,) = parser.parse_streaming()
    assert balance == amount == row["Amount"] == Decimal("-12345.67")


def test_batched_debit_precision() -> None:
    """A valid debit batch must still add up after applying the sign."""
    parser = CamtParser.from_string("""
    <Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">
      <BkToCstmrStmt><Stmt><Id>SYNTH</Id>
        <Ntry><Amt Ccy="EUR">12345.68</Amt><CdtDbtInd>DBIT</CdtDbtInd>
          <NtryDtls>
            <TxDtls><Amt Ccy="EUR">12345.67</Amt></TxDtls>
            <TxDtls><Amt Ccy="EUR">0.01</Amt></TxDtls>
          </NtryDtls>
        </Ntry>
      </Stmt></BkToCstmrStmt>
    </Document>""")
    with localcontext() as ctx:
        ctx.prec = 6
        amounts = parser.get_transactions()["Amount"].tolist()
    assert amounts == [Decimal("-12345.67"), Decimal("-0.01")]
