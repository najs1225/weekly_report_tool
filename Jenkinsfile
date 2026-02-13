pipeline {
  agent any

  triggers {
    cron('0 17 * * 4')
  }

  stages {
    stage('Generate Weekly Report') {
      steps {
        sh '''
          set -euo pipefail
          cd /mnt/d/0.주간업무보고/weekly_report_tool
          pip3 install --user -r requirements.txt
          python3 run_weekly_report.py --config config.yaml
        '''
      }
    }
  }
}
