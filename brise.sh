#!/bin/bash

# Output colors
NORMAL="\\033[0;39m"
RED="\\033[1;31m"
BLUE="\\033[1;34m"

N_workers=3
command=
mode=docker-compose
event_service_host=
services=()
# Default services of each mode, used when --services (-s) is not given.
docker_compose_services=("main-node" "event_service" "worker" "waffle" "searchspace-editor" "mongo-db" "front-end")
docker_compose_remote_services=("main-node" "event_service" "front-end" "worker" "waffle" "searchspace-editor")
k8s_services=("main-node" "event_service" "front-end" "worker" "waffle")
test_services=("mongo-db-test")
override_option=
database=BRISE_db


log() {
  echo -e "$BLUE > $1 $NORMAL"
}

error() {
  echo ""
  echo -e "$RED >>> ERROR - $1$NORMAL"
}

# Prints the scale option of 'docker compose up' when 'worker' is among the services to start.
worker_scale_option() {
  local service
  for service in "${services[@]}"; do
    if [[ "${service}" == "worker" ]]; then
      echo "--scale worker=${N_workers}"
    fi
  done
}

help() {
  echo "-----------------------------------------------------------------------"
  echo "-                 BRISE deployment control script                      -"
  echo "-                                                                     -"
  echo "-                      Available commands:                             -"
  echo "-----------------------------------------------------------------------"
  echo -e -n "$BLUE"
  echo "   > up - Starts specified services. By default starts all services by using docker-compose."
  echo "        Optional parameter:"
  echo "        --mode or -m: Specifies running mode. By default docker-compose."
  echo "                * docker-compose:  Running services locally by docker-compose using bridge networking mode."
  echo "                * docker-compose-remote:  Running services locally by docker-compose except for remote DB. Host networking is used."
  echo "                * k8s:  Disabled in 2.7.0 (it builds folders that do not exist). Was: building new images based on local services description files and running them under Kubernetes control."
  echo "                * test:  Running selected services locally by docker-compose using bridge networking mode."
  echo "        Other optional parameters: "
  echo "        --event_service_host or -e: A parameter that overrides the hostname/IP of an event service."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'EventService.Address' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --event_service_AMQP_port or -eAMQP: A parameter that overrides the AMQP port of an event service."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'EventService.AMQTPort' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --event_service_GUI_port or -eGUI: A parameter that overrides the GUI port of an event service."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'EventService.GUIPort' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --database_host or -db_host: A parameter that overrides the hostname/IP of a BRISE database."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'Database.Address' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --database_port or -db_port: A parameter that overrides the port of a BRISE database."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'Database.Port' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --database_name or -db_name: A parameter that overrides the name of a BRISE database."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'Database.DatabaseName' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --database_user or -db_user: A parameter that overrides the username of a BRISE database."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'Database.DatabaseUser' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --database_pass or -db_pass: A parameter that overrides the password of a BRISE database user."
  echo "                                    Used only in the docker-compose-remote and k8s modes, refused in the others."
  echo "                                    By default equal the 'Database.DatabasePass' in 'deployment_settings/RemoteDeployment.json'"
  echo "        --workers or -w: A parameter that overrides the number of workers."
  echo "                                    By default 3, hardcoded as N_workers at the top of this script"
  echo "        --k8s_docker_hub_name or -k8s_d_n: A parameter to specify the docker hub name that is used by Kubernetes for deployment."
  echo "                                    By default equals to 'master-node'. "
  echo "        --k8s_docker_hub_port or -k8s_d_p: A parameter to specify the local docker hub port that is used by Kubernetes."
  echo "                                    By default equal '5000' "
  echo "        --services or -s: List the services that up, down and restart act on. Without it, each mode uses its own list."
  echo "                                    Not used in the test mode. Has to be at the end of the command."
  echo
  echo "   > down - Stops all BRISE services on the machine/cluster, or only those listed with --services (-s)."
  echo "        Optional parameter:"
  echo "        --mode or -m: Specifies stopping mode. By default docker-compose."
  echo "                * docker-compose:  Stopping services locally by docker-compose"
  echo "                * k8s:  Stopping and deleting all services and deployments under Kubernetes control"
  echo
  echo "   > restart - 'down' and 'up'. Takes the parameters of both."
  echo
  echo "   > clean_database - Cleans the BRISE database."
  echo "        Optional parameter:"
  echo "        --database or -db: A parameter that overwrites the default name of the BRISE database to be cleaned. The default name is 'BRISE_db'"
  echo
  echo "   > help - Display this help message."
  echo -e -n "$NORMAL"
  echo "-----------------------------------------------------------------------"
  echo "- For more information refer to https://github.com/dpukhkaiev/BRISE2 -"
  echo "-----------------------------------------------------------------------"

}

up() {
  if [[ "${mode}" == "docker-compose" ]]; then
        log "Building and deploying BRISE to docker-compose."
        if [[ ${#services[@]} -eq 0 ]]; then
            services=("${docker_compose_services[@]}")
        fi
        docker compose build --build-arg BRISE_EVENT_SERVICE_HOST=$( cat deployment_settings/LocalDeployment.json | jq -r '.EventService.Address' ) \
                             --build-arg BRISE_EVENT_SERVICE_AMQP_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.EventService.AMQTPort' )\
                             --build-arg BRISE_EVENT_SERVICE_GUI_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.EventService.GUIPort' )\
                             --build-arg BRISE_DATABASE_HOST=$( cat deployment_settings/LocalDeployment.json | jq -r '.Database.Address' ) \
                             --build-arg BRISE_DATABASE_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.Database.Port' ) \
                             --build-arg BRISE_DATABASE_NAME=$( cat deployment_settings/LocalDeployment.json | jq -r '.Database.DatabaseName' ) \
                             --build-arg BRISE_DATABASE_USER=$( cat deployment_settings/LocalDeployment.json | jq -r '.Database.DatabaseUser' ) \
                             --build-arg BRISE_DATABASE_PASS=$( cat deployment_settings/LocalDeployment.json | jq -r '.Database.DatabasePass' ) \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_HOST=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.EventServiceHost' ) \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.EventServicePort' ) \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_HOST=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.SearchSpaceEditorHost' ) \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.SearchSpaceEditorPort' ) \
                             --build-arg BRISE_FRONTEND_WAFFLE_HOST=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.WaffleHost' ) \
                             --build-arg BRISE_FRONTEND_WAFFLE_PORT=$( cat deployment_settings/LocalDeployment.json | jq -r '.Frontend.WafflePort' ) \
                              ${services[*]}
        log "Starting ${services[*]}"
        docker compose up -d $(worker_scale_option) ${services[*]}
  elif [[ "${mode}" == "docker-compose-remote" ]]; then
        log "Building and deploying BRISE to docker-compose."
        if [[ ${#services[@]} -eq 0 ]]; then
            services=("${docker_compose_remote_services[@]}")
        fi
        docker compose build --build-arg BRISE_EVENT_SERVICE_HOST="${event_service_host}" \
                             --build-arg BRISE_EVENT_SERVICE_AMQP_PORT="${event_service_AMQP_port}"\
                             --build-arg BRISE_EVENT_SERVICE_GUI_PORT="${event_service_GUI_port}"\
                             --build-arg BRISE_DATABASE_HOST="${database_host}" \
                             --build-arg BRISE_DATABASE_PORT="${database_port}" \
                             --build-arg BRISE_DATABASE_NAME="${database_name}" \
                             --build-arg BRISE_DATABASE_USER="${database_user}" \
                             --build-arg BRISE_DATABASE_PASS="${database_pass}" \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_HOST="${frontend_event_service_host}" \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_PORT="${frontend_event_service_port}" \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_HOST="${frontend_searchspace_editor_host}" \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_PORT="${frontend_searchspace_editor_port}" \
                             --build-arg BRISE_FRONTEND_WAFFLE_HOST="${frontend_waffle_host}" \
                             --build-arg BRISE_FRONTEND_WAFFLE_PORT="${frontend_waffle_port}" \
                              ${services[*]}
        log "Starting ${services[*]}"
        docker compose -f remote_db.yml up -d $(worker_scale_option) ${services[*]}
  elif  [[ "${mode}" == "k8s" ]]; then
        log "Building and starting BRISE K8s deployment based on local service description files."
        if [[ ${#services[@]} -eq 0 ]]; then
            services=("${k8s_services[@]}")
        fi
        for service in "${services[@]}"; do
             if [[ "${service}" != "mongo-db" ]]; then
                docker build --tag "${service}_image" --build-arg BRISE_EVENT_SERVICE_HOST="${event_service_host}" \
                             --build-arg BRISE_EVENT_SERVICE_AMQP_PORT="${event_service_AMQP_port}"\
                             --build-arg BRISE_EVENT_SERVICE_GUI_PORT="${event_service_GUI_port}"\
                             --build-arg BRISE_DATABASE_HOST="${database_host}" \
                             --build-arg BRISE_DATABASE_PORT="${database_port}" \
                             --build-arg BRISE_DATABASE_NAME="${database_name}" \
                             --build-arg BRISE_DATABASE_USER="${database_user}" \
                             --build-arg BRISE_DATABASE_PASS="${database_pass}" \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_HOST="${frontend_event_service_host}" \
                             --build-arg BRISE_FRONTEND_EVENT_SERVICE_PORT="${frontend_event_service_port}" \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_HOST="${frontend_searchspace_editor_host}" \
                             --build-arg BRISE_FRONTEND_SEARCHSPACE_EDITOR_PORT="${frontend_searchspace_editor_port}" \
                             --build-arg BRISE_FRONTEND_WAFFLE_HOST="${frontend_waffle_host}" \
                             --build-arg BRISE_FRONTEND_WAFFLE_PORT="${frontend_waffle_port}" \
                                                        "./${service}/"
                docker tag "${service}_image:latest" "${k8s_docker_hub_name}:${k8s_docker_hub_port}/local/${service}_image"
                docker push "${k8s_docker_hub_name}:${k8s_docker_hub_port}/local/${service}_image"
             fi
             kubectl create -f "./K8s/${service}-deployment.yaml"
             if [[ "${k8s_docker_hub_name}" != "master-node" ]] || [[ "${k8s_docker_hub_port}" != "5000" ]]; then
                if [[ "${service}" != "mongo-db" ]]; then
                    kubectl set image "deployment.apps/${service//[_]/-}" "*=${k8s_docker_hub_name}:${k8s_docker_hub_port}/local/${service}_image"
                fi
             fi
             if [[ "${service}" == "worker" ]]; then
                  kubectl scale deployment.apps/worker --replicas=${N_workers}
             elif [[ "${service}" == "event_service" ]]; then
                  kubectl create -f ./K8s/event_service-service-NodePort.yaml
             elif [[ "${service}" == "front-end" ]]; then
                  kubectl create -f ./K8s/front-end-service-NodePort.yaml
             elif [[ "${service}" == "mongo-db" ]]; then
                  kubectl create -f ./K8s/mongo-db-service-NodePort.yaml
             fi
        done
  elif [[ "${mode}" == "test" ]]; then
        log "Building and deploying TEST-BRISE to docker-compose."
        services=("${test_services[@]}")
        docker compose build --build-arg BRISE_DATABASE_HOST=$( cat deployment_settings/TestDeployment.json | jq -r '.Database.Address' ) \
                             --build-arg BRISE_DATABASE_PORT=$( cat deployment_settings/TestDeployment.json | jq -r '.Database.Port' ) \
                             --build-arg BRISE_DATABASE_NAME=$( cat deployment_settings/TestDeployment.json | jq -r '.Database.DatabaseName' ) \
                             --build-arg BRISE_DATABASE_USER=$( cat deployment_settings/TestDeployment.json | jq -r '.Database.DatabaseUser' ) \
                             --build-arg BRISE_DATABASE_PASS=$( cat deployment_settings/TestDeployment.json | jq -r '.Database.DatabasePass' ) \
                              ${services[*]}
        log "Starting ${services[*]}"
        docker compose up -d ${services[*]}
  else
        error "Wrong mode."
        help
  fi
}

down() {
  if [[ "${mode}" == "docker-compose" ]] || [[ "${mode}" == "docker-compose-remote" ]] || [[ "${mode}" == "test" ]]; then
        if [[ ${#services[@]} -eq 0 ]]; then
            log "Stopping docker-compose deployment of all BRISE services."
        else
            log "Stopping docker-compose deployment of BRISE services: ${services[*]}."
        fi
        docker compose down ${services[*]}
   elif  [[ "${mode}" == "k8s" ]]; then
        if [[ ${#services[@]} -eq 0 ]]; then
            services=("${k8s_services[@]}")
        fi
        log "Stopping K8s deployment of BRISE services: ${services[*]}."
        for service in "${services[@]}"; do
             kubectl delete -f "./K8s/${service}-deployment.yaml"
             if [[ "${service}" == "event_service" ]]; then
                kubectl delete -f ./K8s/event_service-service-NodePort.yaml
             fi
             if [[ "${service}" == "front-end" ]]; then
                kubectl delete -f ./K8s/front-end-service-NodePort.yaml
             fi
             if [[ "${service}" == "mongo-db" ]]; then
                kubectl delete -f ./K8s/mongo-db-service-NodePort.yaml
             fi
        done
   else
        error "Wrong mode"
        help
   fi
}

restart(){
    if [[ ${#services[@]} -eq 0 ]]; then
        log "Restarting BRISE services."
    else
        log "Restarting ${services[*]}"
    fi
    down
    up
}

dependency_check(){
    if ! command -v jq >/dev/null 2>&1 ; then
        error "Please install the required package jq"
        exit
    fi
    if ! command -v docker >/dev/null 2>&1 ; then
        error "Please install the required package docker"
        exit
    fi

    if [[ "${mode}" == "k8s" ]]; then
        if ! command -v kubectl >/dev/null 2>&1 ; then
        error "Please install the required package kubectl"
        exit
        fi
    fi
    if [[ "${mode}" == "docker-compose" ]] || [[ "${mode}" == "docker-compose-remote" ]]|| [[ "${mode}" == "test" ]]; then
        if ! command -v docker compose >/dev/null 2>&1 ; then
        error "Please install the required package docker-compose"
        exit
        fi
    fi
}

clean_database() {
    container_name=mongo-db
    container_prev_state=

    if [[ $(docker ps --filter "name=^/$container_name$" --format '{{.Names}}') == $container_name ]]; then
        container_prev_state=1
    else
        container_prev_state=0
        docker compose up -d --build mongo-db
    fi

    while true; do
        sleep 1
        docker exec -it -i mongo-db mongo $database --eval "db.serverStatus()" > /dev/null 2>&1 == 0 || break
    done

    docker exec -it -i mongo-db mongo $database --eval "db.dropDatabase();"

    if [[ $container_prev_state == 0 ]]; then
        docker compose stop mongo-db
    fi
}

if [[ -z ${1}  ]]; then
  help
else
    dependency_check
    event_service_host=$( cat deployment_settings/RemoteDeployment.json | jq -r '.EventService.Address' )
    event_service_AMQP_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.EventService.AMQTPort' )
    event_service_GUI_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.EventService.GUIPort' )
    database_host=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Database.Address' )
    database_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Database.Port' )
    database_name=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Database.DatabaseName' )
    database_user=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Database.DatabaseUser' )
    database_pass=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Database.DatabasePass' )
    frontend_event_service_host=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.EventServiceHost' )
    frontend_event_service_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.EventServicePort' )
    frontend_searchspace_editor_host=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.SearchSpaceEditorHost' )
    frontend_searchspace_editor_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.SearchSpaceEditorPort' )
    frontend_waffle_host=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.WaffleHost' )
    frontend_waffle_port=$( cat deployment_settings/RemoteDeployment.json | jq -r '.Frontend.WafflePort' )
    k8s_docker_hub_name='master-node'
    k8s_docker_hub_port='5000'

    command=$1
    shift

    while [[ "$1" != "" ]]; do
        case $1 in
            -m | --mode )
                shift
                mode=$1
                if [[ "${mode}" != "docker-compose" ]] && [[ "${mode}" != "docker-compose-remote" ]] && [[ "${mode}" != "k8s" ]] && [[ "${mode}" != "test" ]]; then
                    error "Wrong parameter --mode (-m)"
                    help
                    exit 1
                fi
                if [[ "${mode}" == "k8s" ]] && [[ "${command}" != "down" ]]; then
                    error "The k8s mode is disabled in 2.7.0: it builds folders that do not exist (see K8s/README.md). Only 'down -m k8s' works."
                    exit 1
                fi
                ;;

            -e | --event_service_host )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    event_service_host=$1
                else
                    error "Wrong parameter --event_service_host (-e)"
                    help
                    exit 1
                fi
                ;;

            -eAMQP | --event_service_AMQP_port )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    event_service_AMQP_port=$1
                else
                    error "Wrong parameter --event_service_AMQP_port (-eAMQP)"
                    help
                    exit 1
                fi
                ;;

            -eGUI | --event_service_GUI_port )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    event_service_GUI_port=$1
                else
                    error "Wrong parameter --event_service_GUI_port (-eGUI)"
                    help
                    exit 1
                fi
                ;;

            -db_host | --database_host )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    database_host=$1
                else
                    error "Wrong parameter --database_host (-db_host)"
                    help
                    exit 1
                fi
                ;;

            -db_port | --database_port )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    database_port=$1
                else
                    error "Wrong parameter --database_port (-db_port)"
                    help
                    exit 1
                fi
                ;;

            -db_name | --database_name )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    database_name=$1
                else
                    error "Wrong parameter --database_name (-db_name)"
                    help
                    exit 1
                fi
                ;;

            -db_user | --database_user )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    database_user=$1
                else
                    error "Wrong parameter --database_user (-db_user)"
                    help
                    exit 1
                fi
                ;;

            -db_pass | --database_pass )
                override_option=${override_option:-$1}
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    database_pass=$1
                else
                    error "Wrong parameter --database_pass (-db_pass)"
                    help
                    exit 1
                fi
                ;;

            -w | --workers )
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]]; then
                    N_workers=$1
                else
                    error "Wrong parameter --workers (-w)"
                    help
                    exit 1
                fi
                if ! [[ "$N_workers" =~ ^[0-9]+$ ]]; then
                    error "Wrong number of workers"
                    help
                    exit 1
                fi
                ;;


            -db | --database )
                shift
                if [[ "${command}" == "clean_database" ]]; then
                    database=$1
                else
                    error "Wrong parameter --database (-db)"
                    help
                    exit 1
                fi
                ;;

            -k8s_d_n | --k8s_docker_hub_name )
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]] && [[ "${mode}" == "k8s" ]]; then
                    k8s_docker_hub_name=$1
                else
                    error "Wrong parameter --k8s_docker_hub_name"
                    help
                    exit 1
                fi
                ;;

            -k8s_d_p | --k8s_docker_hub_port )
                shift
                if [[ "${command}" == "up" ]] || [[ "${command}" == "restart" ]] && [[ "${mode}" == "k8s" ]]; then
                    k8s_docker_hub_port=$1
                else
                    error "Wrong parameter --k8s_docker_hub_name"
                    help
                    exit 1
                fi
                ;;

            -s | --services )
                shift
                services=()
                i=0
                while [[ "$1" != "" ]]; do
                    services[$i]=$1
                    i=${i}+1
                    shift
                done
                ;;

            * )
                help
                exit 1
        esac
        shift
    done
    if [[ "${mode}" == "test" ]] && [[ ${#services[@]} -gt 0 ]]; then
        error "Parameter --services (-s) is not used in the test mode"
        help
        exit 1
    fi
    if [[ -n "${override_option}" ]] && { [[ "${mode}" == "docker-compose" ]] || [[ "${mode}" == "test" ]]; }; then
        error "Parameter ${override_option} is used only in the docker-compose-remote and k8s modes, not in the ${mode} mode"
        help
        exit 1
    fi
    dependency_check
fi

${command}
