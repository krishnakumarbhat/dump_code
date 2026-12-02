Edge UDP batch results
======================

Open index.html first.

Source folder : C:\Users\ouymc2\Desktop\dump_code\edge_hdf\udp
Plot config   : ConfigBatchUDP.xml
Signal config : batch_udp_plot_config.json
Datasets      : 24 (11 input/output pairs, 13 self-pairs)

Layout
  interactive_plot/   Interactive Plot overlay HTML per dataset/sensor
  interactive_plot/big_script/   ordered CDC -> RDD -> Detection -> AF -> Tracker analysis
  udp_kpi/            UDP KPI pages per compared pair
  inputs/             Inputs_batch.json handed to the plotter
  configs/            exact XML + plot JSON used for this run
  logs/               per-step stdout/stderr

Notes
  - Each file is paired with an input/output counterpart by capture stem when one exists.
  - Files without a reference capture are self-paired: the same HDF is used as input and
    output, so every overlay delta is zero by construction. Use them for signal inspection,
    not for regression conclusions.
  - DC_HDF_FORMAT (00_metadata/01_Scan_Index/...) and non-MUDP CAN layouts are skipped
    and listed with the reason in index.html.
  - The in-run KPI ZMQ server is not used; UDP KPI runs separately in HDF mode.
