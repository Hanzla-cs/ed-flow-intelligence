"""Rebuild tiny fictional XLSX test inputs; never a demo/analytics data source."""
from pathlib import Path
from openpyxl import Workbook

if __name__ == '__main__':
    workbook = Workbook()
    notes = workbook.active
    notes.title = 'Read me first'
    notes.append(['Description'])
    notes.append(['Fictional test fixtures only. Not WVMC data.'])
    staffing = workbook.create_sheet('Hourly Capacity')
    staffing.append(['hour_start','providers_on_duty','rn_scheduled','rn_actual','inpatient_beds_available'])
    staffing.append(['2025-01-01T09:00:00',2,4,3,5])
    staffing.append(['2025-01-01T10:00:00',3,4,4,2])
    visits = workbook.create_sheet('ED Encounters')
    visits.append(['visit_id','arrival_datetime','triage_datetime','provider_datetime',
                   'disposition_decision_datetime','departure_datetime','disposition','age','chief_complaint','extra'])
    visits.append(['TEST-001','2025-01-01T09:00:00','2025-01-01T09:10:00','2025-01-01T09:20:00',
                   '2025-01-01T10:00:00','2025-01-01T11:00:00','HOME',30,'Test complaint','preserve'])
    visits.append(['TEST-002','2025-01-01T10:00:00',None,None,None,'2025-01-01T10:30:00','EXIT',999,None,'=1+1'])
    workbook.create_sheet('Empty sheet')
    workbook.save(Path(__file__).with_name('multi_sheet.xlsx'))
