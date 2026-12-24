// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Script} from "forge-std/Script.sol";
import {LeaseRegistry} from "../src/LeaseRegistry.sol";

contract DeploySepolia is Script {
    function run() external returns (LeaseRegistry registry) {
        uint256 deployerKey = vm.envUint("LEASE_DEPLOYER_PRIVATE_KEY");
        vm.startBroadcast(deployerKey);
        registry = new LeaseRegistry();
        vm.stopBroadcast();
    }
}
